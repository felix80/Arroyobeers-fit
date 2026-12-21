from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import os

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from . import garmin_credentials as vault
from .garmin_personal import GarminError, GarminHTTPError


class GarminIndividualTests(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)/"vault"
        self.root.mkdir(mode=0o700)
        self.keyfile=Path(tmp.name)/"key"
        self.keyfile.write_bytes(os.urandom(32))
        self.keyfile.chmod(0o600)
        cfg=self.settings(DEBUG=False,GARMIN_INDIVIDUAL_ENABLED=True,
                           GARMIN_INDIVIDUAL_ROOT=str(self.root),
                           GARMIN_INDIVIDUAL_KEY_FILE=str(self.keyfile))
        cfg.enable()
        self.addCleanup(cfg.disable)
        self.u=get_user_model().objects.create_user("synthetic-vault-a")
        self.v=get_user_model().objects.create_user("synthetic-vault-b")
        self.a="synthetic-key-"+"a"*32
        self.b="synthetic-key-"+"b"*32
        p=patch("training.garmin_credentials.PersonalAPI.authenticate",autospec=True)
        self.auth=p.start()
        self.addCleanup(p.stop)

    def connect(self,u=None,key=None):
        return vault.connect(u or self.u,key or self.a,own_account_confirmed=True)

    def test_explicit_consent_and_feature_off(self):
        self.assertEqual(vault.status(self.u)["status"],"not_connected")
        with self.assertRaises(vault.CredentialError):
            vault.connect(self.u,self.a)
        with self.assertRaises(vault.CredentialError):
            self.connect(key="short")
        with self.settings(GARMIN_INDIVIDUAL_ENABLED=False):
            with self.assertRaises(vault.CredentialError):self.connect()
        with self.settings(DEBUG=True):
            with self.assertRaises(vault.CredentialError):self.connect()
        self.auth.assert_not_called()

    def test_verified_encrypted_and_reopened(self):
        r=self.connect()
        self.assertEqual(r["status"],"verified")
        self.assertFalse(r["show_key_input"])
        self.assertNotIn(self.a,str(r))
        self.auth.assert_called_once()
        p=self.root/f"{self.u.pk}.vault"
        self.assertEqual(p.stat().st_mode&0o777,0o600)
        self.assertNotIn(self.a.encode(),p.read_bytes())
        self.assertEqual(vault.status(self.u),{k:v for k,v in r.items() if k!="saved"})
        self.assertTrue(vault.status(self.v)["show_key_input"])
        self.auth.assert_called_once()

    def test_failed_replacement_preserves_old_connection(self):
        self.connect()
        p=self.root/f"{self.u.pk}.vault"
        before=p.read_bytes()
        for exc,state in [(GarminHTTPError(401),"rejected"),(GarminHTTPError(429),"retry"),
                          (GarminError("synthetic network failure"),"retry")]:
            self.auth.side_effect=exc
            self.assertEqual(self.connect(key=self.b),{"status":state,"saved":False})
            self.assertEqual(p.read_bytes(),before)
        self.auth.side_effect=None
        self.assertTrue(self.connect(key=self.b)["saved"])
        self.assertNotEqual(p.read_bytes(),before)

    def test_duplicate_key_cross_owner_and_independent_connections(self):
        self.connect()
        with self.assertRaises(vault.CredentialError):self.connect(self.v)
        self.auth.assert_called_once()
        self.connect(self.v,self.b)
        self.assertEqual(vault.status(self.v)["status"],"verified")
        vault.disconnect(self.u,explicit_confirmation=True)
        self.assertEqual(vault.status(self.v)["status"],"verified")
        self.assertEqual(vault.status(self.u)["status"],"not_connected")

    def test_check_expiry_failure_and_disconnect_even_when_disabled(self):
        self.connect()
        with patch("training.garmin_credentials.timezone.now",return_value=timezone.now()+timedelta(days=2)):
            r=vault.status(self.u)
            self.assertEqual(r["status"],"verification_due")
            self.assertFalse(r["show_key_input"])
        self.auth.side_effect=GarminHTTPError(503)
        self.assertEqual(vault.recheck(self.u)["status"],"retry")
        self.assertFalse(vault.status(self.u)["show_key_input"])
        self.auth.side_effect=GarminHTTPError(401)
        self.assertTrue(vault.recheck(self.u)["show_key_input"])
        self.auth.side_effect=None
        self.assertEqual(vault.recheck(self.u)["status"],"verified")
        with self.settings(GARMIN_INDIVIDUAL_ENABLED=False):
            with self.assertRaises(vault.CredentialError):vault.disconnect(self.u)
            r=vault.disconnect(self.u,explicit_confirmation=True)
        self.assertTrue(r["live_credential_removed"])
        self.assertFalse(r["provider_key_revoked"])
        self.assertFalse(r["backups_erased"])
        self.assertFalse((self.root/f"{self.u.pk}.vault").exists())

    def test_tamper_and_cross_owner_copy_fail_closed(self):
        self.connect()
        p=self.root/f"{self.u.pk}.vault"
        q=self.root/f"{self.v.pk}.vault"
        raw=p.read_bytes()
        q.write_bytes(raw);q.chmod(0o600)
        with self.assertRaises(vault.CredentialError):vault.status(self.v)
        with self.assertRaises(vault.CredentialError):self.connect(self.v,self.b)
        q.unlink()
        p.write_bytes(raw[:-1]+bytes([raw[-1]^1]))
        with self.assertRaises(vault.CredentialError):vault.status(self.u)
        with self.assertRaises(vault.CredentialError):vault.disconnect(self.u,explicit_confirmation=True)

    def test_wrong_key_permissions_and_missing_key_fail_closed(self):
        self.connect()
        self.keyfile.chmod(0o644)
        with self.assertRaises(vault.CredentialError):vault.status(self.u)
        self.keyfile.chmod(0o600)
        self.keyfile.write_bytes(os.urandom(32))
        with self.assertRaises(vault.CredentialError):vault.status(self.u)
        self.keyfile.unlink()
        with self.assertRaises(vault.CredentialError):vault.status(self.u)

    def test_disabled_owner_and_id_reuse(self):
        self.connect()
        original_pk=self.u.pk
        self.u.is_active=False
        self.u.save(update_fields=["is_active"])
        with self.assertRaises(vault.CredentialError):vault.status(self.u)
        self.u.delete()
        new=get_user_model().objects.create_user("synthetic-new",pk=original_pk)
        with self.assertRaises(vault.CredentialError):vault.status(new)
        with self.assertRaises(vault.CredentialError):self.connect(new,self.b)

    def test_twenty_mock_connections_isolated(self):
        users=[get_user_model().objects.create_user(f"synthetic-club-{i}") for i in range(20)]
        for i,u in enumerate(users):
            self.assertTrue(self.connect(u,f"synthetic-club-key-{i:032d}")["saved"])
        self.assertEqual(len(list(self.root.glob("*.vault"))),20)
        for u in users:
            self.assertEqual(vault.status(u)["status"],"verified")
        for u in users:
            vault.disconnect(u,explicit_confirmation=True)
        self.assertEqual(len(list(self.root.glob("*.vault"))),0)
        self.assertEqual(self.auth.call_count,20)
