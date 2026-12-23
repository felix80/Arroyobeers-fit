from datetime import date
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase, override_settings
from garmin_ingest.quality import explicit_review_windows, channel_coverage
from training.activity_series import capture, prepare_key
from training.archived_quality import audit
from training.models import Activity, ActivityQualityCache, ActivitySeries
from training.test_archived_timing import series, START
from training.test_fit_import import sample_fit


class ExplicitQualityTests(SimpleTestCase):
    def test_partial_pair_does_not_invent_initial_or_final_run(self):
        s=series()
        s["elapsed_seconds"]=40
        s["timer_events"]=[{"timestamp_utc_s":START+t,"kind":k} for t,k in
                           [(2,"stop"),(5,"start"),(15,"stop"),(20,"start")]]
        self.assertEqual(explicit_review_windows(s),[(START+6,START+14)])
        s["timer_events"].reverse()
        self.assertEqual(explicit_review_windows(s),[])

    def test_no_bridging_pause_or_duplicate_start(self):
        s=series()
        s["elapsed_seconds"]=50
        s["timer_events"]=[{"timestamp_utc_s":START+t,"kind":k} for t,k in
                           [(0,"start"),(10,"stop"),(12,"start"),(13,"start"),(20,"stop"),
                            (25,"start"),(35,"stop"),(40,"start")]]
        self.assertEqual(explicit_review_windows(s),[(START+1,START+9),(START+26,START+34)])

    def test_gap_counts_and_zeros(self):
        s=series()
        s["records"]=[{"timestamp_utc_s":START+t, "power_w":p,"hr_bpm":h}
                      for t,p,h in [(1,0,110),(2,None,0),(4,200,None),(5,3001,120)]]
        report=channel_coverage(s,[(START+1,START+6)])
        p=report["power_w"]
        self.assertEqual((p["observed"],p["zero_observations"],p["missing"],p["invalid_values"],
                          p["record_gaps"],p["longest_missing_run_s"]),(2,1,3,1,1,2))
        self.assertEqual(report["hr_bpm"]["observed"],2)
        self.assertEqual(report["hr_bpm"]["zero_observations"],0)


class ArchiveQualityTests(TestCase):
    def setUp(self):
        self.user=get_user_model().objects.create_user("test_a")
        self.other=get_user_model().objects.create_user("test_b")
        self.raw=sample_fit(records=[0,100,200],hr_records=[110,0,130])
        self.key=b"x"*32

    def add(self,user):
        a=Activity.objects.create(user=user,title="Example",date=date(2026,1,15),minutes=60,
                                  source="garmin",garmin_activity_id="1",file_digest=sha256(self.raw).hexdigest())
        capture(a,user.pk,self.raw,self.key,"Europe/Madrid")
        return a

    def test_cache_integrity_scope_and_invalidation(self):
        a=self.add(self.user)
        self.add(self.other)
        Activity.objects.create(user=self.user,title="Unarchived",date=date(2026,1,16),minutes=30)
        as_of=date(2026,1,20)
        first=audit(self.user,self.key,as_of,write_cache=True)
        self.assertEqual((first["activities_closed"],first["archived_closed"],first["computed"],first["failed"]),(2,1,1,0))
        self.assertEqual(first["calendar"]["7"]["verified_rest_days"],0)
        self.assertEqual(ActivityQualityCache.objects.count(),1)
        self.assertEqual(audit(self.user,self.key,as_of)["cache_hits"],1)
        c=ActivityQualityCache.objects.get()
        c.payload=b"corrupt"
        c.save(update_fields=["payload"])
        self.assertEqual(audit(self.user,self.key,as_of,write_cache=True)["computed"],1)
        a.date=date(2026,1,16)
        a.save(update_fields=["date"])
        self.assertEqual(audit(self.user,self.key,as_of,write_cache=True)["computed"],1)
        row=ActivitySeries.objects.get(activity=a)
        row.payload=bytes(row.payload[:-1])+bytes([row.payload[-1]^1])
        row.save(update_fields=["payload"])
        result=audit(self.user,self.key,as_of)
        self.assertEqual((result["failed"],result["cache_hits"]),(1,0))
        a.delete()
        self.assertFalse(ActivityQualityCache.objects.exists())

    def test_global_archive_key_not_replaced_for_second_owner(self):
        self.add(self.user)
        with TemporaryDirectory() as root, patch("training.activity_series.KEY_PATH",Path(root)/"key"):
            with self.assertRaises(FileNotFoundError):
                prepare_key(self.other.pk,create=True)
            self.assertFalse((Path(root)/"key").exists())

    @override_settings(DEBUG=False)
    def test_command_requires_owner_confirmation(self):
        with self.assertRaises(CommandError):
            call_command("audit_activity_quality",username=self.user.username)
