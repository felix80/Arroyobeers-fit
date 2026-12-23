from contextlib import closing
from io import StringIO
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from unittest.mock import patch, Mock

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, SimpleTestCase, override_settings
from rest_framework.authtoken.models import Token

from training.maintenance import snapshot, read_sync_events, record_sync_event, save_latest_backup, retained_backups, restore_offline
from training.garmin_personal import GarminError
from training.models import Profile


class BackupTests(SimpleTestCase):
    def make_db(self, path):
        conn = sqlite3.connect(path)
        path.chmod(0o600)
        conn.executescript("""
        CREATE TABLE django_migrations(app TEXT, name TEXT);
        INSERT INTO django_migrations VALUES('training','test');
        CREATE TABLE auth_user(id INTEGER PRIMARY KEY);
        CREATE TABLE training_activity(id INTEGER, user_id INTEGER REFERENCES auth_user(id));
        CREATE TABLE authtoken_token(key TEXT);
        CREATE TABLE django_session(session_key TEXT);
        INSERT INTO auth_user VALUES(1);
        INSERT INTO training_activity VALUES(1,1);
        INSERT INTO authtoken_token VALUES('old token');
        INSERT INTO django_session VALUES('old session');
        """)
        return conn

    def test_snapshot_and_restore_dont_change_live_database(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            source = root / "db.sqlite3"
            with closing(self.make_db(source)) as live:
                live.execute("PRAGMA journal_mode=WAL")
                live.execute("INSERT INTO training_activity VALUES(2,1)")
                live.commit()
                saved = snapshot(source, root / "auto")
                restored = snapshot(saved, root / "restore", prefix="restore-ready", revoke_sessions=True)
                self.assertEqual(saved.stat().st_mode & 0o777, 0o600)
                self.assertEqual(live.execute("SELECT COUNT(*) FROM authtoken_token").fetchone()[0], 1)
                with closing(sqlite3.connect(restored)) as copy:
                    self.assertEqual(copy.execute("SELECT COUNT(*) FROM training_activity").fetchone()[0], 2)
                    self.assertEqual(copy.execute("SELECT COUNT(*) FROM authtoken_token").fetchone()[0], 0)
                    self.assertEqual(copy.execute("SELECT COUNT(*) FROM django_session").fetchone()[0], 0)
                self.assertFalse(Path(str(restored)+"-wal").exists())

    def test_offline_swap_and_emergency(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            source = root / "db.sqlite3"
            self.make_db(source).close()
            prepared = snapshot(source, root / "restore", prefix="restore-ready", revoke_sessions=True)
            with closing(sqlite3.connect(source)) as live:
                live.execute("INSERT INTO training_activity VALUES(2,1)")
                live.commit()
            with self.assertRaises(ValueError):
                restore_offline(prepared, source, [("training","missing")])
            emergency = restore_offline(prepared, source, [("training","test")])
            with closing(sqlite3.connect(source)) as live:
                self.assertEqual(live.execute("SELECT COUNT(*) FROM training_activity").fetchone()[0], 1)
                self.assertEqual(live.execute("SELECT COUNT(*) FROM authtoken_token").fetchone()[0], 0)
            with closing(sqlite3.connect(emergency)) as previous:
                self.assertEqual(previous.execute("SELECT COUNT(*) FROM training_activity").fetchone()[0], 2)
                self.assertEqual(previous.execute("SELECT COUNT(*) FROM authtoken_token").fetchone()[0], 1)

    def test_restore_guard_blocks_active_service_and_open_db(self):
        from training.management.commands.apply_restore import assert_offline, STOPPED
        with TemporaryDirectory() as d:
            live = Path(d) / "db.sqlite3"
            live.touch()
            with patch("training.management.commands.apply_restore.subprocess.run",return_value=Mock(stdout="active",returncode=0)):
                with self.assertRaises(ValueError):
                    assert_offline(live)
            results = [Mock(stdout="inactive",returncode=3)] * len(STOPPED) + [Mock(returncode=0)]
            with patch("training.management.commands.apply_restore.subprocess.run",side_effect=results):
                with self.assertRaises(ValueError):
                    assert_offline(live)
            results[-1] = Mock(returncode=1)
            with patch("training.management.commands.apply_restore.subprocess.run",side_effect=results):
                assert_offline(live)

    def test_restore_guard_includes_individual_sync(self):
        from training.management.commands.apply_restore import STOPPED
        self.assertIn("arroyobeers-garmin-individual.timer",STOPPED)
        self.assertIn("arroyobeers-garmin-individual.service",STOPPED)

    def test_apply_requires_confirmation(self):
        with self.assertRaises(CommandError):
            call_command("apply_restore", "any.sqlite3")

    def test_invalid_backup_not_published(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            source = root / "db.sqlite3"
            source.write_bytes(b"not sqlite")
            source.chmod(0o600)
            with self.assertRaises((ValueError, sqlite3.Error)):
                snapshot(source, root / "auto")
            self.assertEqual(list((root / "auto").iterdir()), [])

    def test_retention_preserves_manual_and_unsafe_files(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            source = root / "db.sqlite3"
            self.make_db(source).close()
            for _ in range(3):
                snapshot(source, root / "auto")
            manual = root / "auto" / "manual.sqlite3"
            manual.touch()
            symlink = root / "auto" / "auto-20200101T000000000000Z.sqlite3"
            symlink.symlink_to(manual)
            latest = save_latest_backup(source, root / "auto")
            self.assertEqual(retained_backups(root / "auto"), [latest])
            with patch("training.maintenance.snapshot", side_effect=ValueError("test")):
                with self.assertRaises(ValueError):
                    save_latest_backup(source, root / "auto")
            self.assertEqual(retained_backups(root / "auto"), [latest])
            self.assertTrue(manual.exists())
            self.assertTrue(symlink.is_symlink())

    def test_rehearsal_preserves_source_and_rejects_unknown_migrations(self):
        from training.infrastructure import rehearsal
        with TemporaryDirectory() as d:
            root=Path(d)
            source=root/"db.sqlite3"
            self.make_db(source).close()
            original=source.read_bytes()
            result=rehearsal(source,[("training","test")])
            self.assertTrue(result["verified"])
            self.assertTrue(result["temporary_copy_removed"])
            self.assertEqual(source.read_bytes(),original)
            self.assertEqual(list(root.iterdir()),[source])
            with closing(sqlite3.connect(source)) as conn:
                conn.execute("INSERT INTO django_migrations VALUES('training','future')")
                conn.commit()
            with self.assertRaises(ValueError):
                rehearsal(source,[("training","test")])
            self.assertEqual(list(root.iterdir()),[source])
            prepared=snapshot(source,root/"restore",prefix="restore-ready",revoke_sessions=True)
            with self.assertRaises(ValueError):
                restore_offline(prepared,source,[("training","test")],exact_schema=True)

    def test_prepare_command_no_live_mutation(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            source = root / "db.sqlite3"
            self.make_db(source).close()
            saved = snapshot(source, root / "auto")
            with patch("training.management.commands.prepare_restore.Path.home", return_value=root):
                with override_settings(DEBUG=False):
                    output = StringIO()
                    call_command("prepare_restore", str(saved), stdout=output)
                    self.assertIn("No se ha cambiado", output.getvalue())
                    self.assertEqual(len(list((root / "backups-arroyobeers" / "restore").glob("restore-ready-*.sqlite3"))), 1)


class SyncStatusTests(TestCase):
    def test_bounded_and_no_extra_fields(self):
        with TemporaryDirectory() as d:
            path = Path(d) / "status.json"
            for _ in range(25):
                record_sync_event("ok", {"imported": 1, "api_key": "SECRET", "skipped": "PRIVATE"}, path)
            rows = read_sync_events(path)
            self.assertEqual(len(rows), 20)
            self.assertEqual(rows[-1]["counts"], {"imported": 1})
            self.assertNotIn("SECRET", path.read_text())
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    @override_settings(DEBUG=False)
    def test_garmin_failure_recorded(self):
        with TemporaryDirectory() as root, patch("training.garmin_queue.ROOT", Path(root)), patch("training.management.commands.sync_garmin_personal.load_config", side_effect=GarminError("Fallo de prueba")), patch("training.management.commands.sync_garmin_personal.record_sync_event") as log:
            with self.assertRaises(CommandError):
                call_command("sync_garmin_personal")
            self.assertEqual([x.args[0] for x in log.call_args_list], ["started", "garmin_error"])


class ClubMemberTests(TestCase):
    def test_create_disable_reset_and_list(self):
        with patch("training.management.commands.club_members.new_password",return_value="test-strong-password!"):
            call_command("club_members", "create", "rider_test", stdout=StringIO())
        user = get_user_model().objects.get(username="rider_test")
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertTrue(user.check_password("test-strong-password!"))
        self.assertTrue(Profile.objects.filter(user=user).exists())
        token = Token.objects.create(user=user)
        call_command("club_members", "disable", "rider_test", stdout=StringIO())
        user.refresh_from_db()
        self.assertFalse(user.is_active)
        self.assertFalse(Token.objects.filter(key=token.key).exists())
        call_command("club_members", "enable", "rider_test", stdout=StringIO())
        user.refresh_from_db()
        self.assertTrue(user.is_active)
        Token.objects.create(user=user)
        with patch("training.management.commands.club_members.new_password",return_value="another-test-password!"):
            call_command("club_members", "password", "rider_test", stdout=StringIO())
        user.refresh_from_db()
        self.assertTrue(user.check_password("another-test-password!"))
        self.assertFalse(Token.objects.filter(user=user).exists())
        out = StringIO()
        call_command("club_members", "list", stdout=out)
        self.assertIn("rider_test", out.getvalue())
        self.assertNotIn("another-test-password!", out.getvalue())

    def test_admin_and_demo_protected(self):
        get_user_model().objects.create_user("admin_test",is_staff=True)
        for username in ("admin_test","demo"):
            with self.assertRaises(CommandError):
                call_command("club_members", "disable", username, stdout=StringIO())
            with self.assertRaises(CommandError):
                call_command("club_members", "create", username, stdout=StringIO())
