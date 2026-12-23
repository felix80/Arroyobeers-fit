from datetime import date
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.core.management import call_command
from django.core.management.base import CommandError
from garmin_ingest.timing import reconcile
from training.activity_series import aad,encrypt
from training.models import Activity,ActivitySeries,ActivityQualityCache,FTPRecord,Workout
from training.physiology_load import report
from training.test_archived_timing import START,series
from training.test_device_audit import body

DAY=date(2026,1,15)
AS_OF=date(2026,1,20)


class PhysiologyLoadTests(TestCase):
    def setUp(self):
        self.user=get_user_model().objects.create_user("test_a")
        self.other=get_user_model().objects.create_user("test_b")
        self.key=b"x"*32

    def add(self,user,digest="a"*64,*,offset=0):
        s=series()
        s.update(start_utc_s=START+offset,elapsed_seconds=3600,timer_seconds=3600,
                 fit_sha256=digest,timer_verified=True,
                 timer_events=[{"timestamp_utc_s":START+offset,"kind":"start"},
                               {"timestamp_utc_s":START+offset+3600,"kind":"stop"}],
                 records=[{"timestamp_utc_s":START+offset+i,"power_w":200,"hr_bpm":150} for i in range(3600)])
        s["timer_grid"]=reconcile(s)
        metadata=body()["metadata"]
        metadata["recorded_config"]={"configured_ftp_w":{"status":"recorded_candidate","value":200},
                                     "configured_hrmax_bpm":{"status":"recorded_candidate","value":200}}
        a=Activity.objects.create(user=user,title="Example",date=DAY,minutes=60,source="garmin",file_digest=digest)
        encrypted,n=encrypt({"version":1,"series":s,"metadata":metadata},self.key,aad(user.pk,a.pk,digest))
        ActivitySeries.objects.create(activity=a,source_digest=digest,payload=encrypted,plain_bytes=n,stored_bytes=len(encrypted))
        return a

    def test_scoped_scenarios_cache_and_rpe(self):
        a=self.add(self.user)
        self.add(self.other)
        Activity.objects.create(user=self.user,title="Unarchived",date=date(2026,1,16),minutes=45)
        FTPRecord.objects.create(user=self.user,date=DAY,watts=250)
        Workout.objects.create(user=self.user,date=DAY,title="Ride",minutes=60,completed=True,
                               linked_activity=a,actual_minutes=60,rpe=7)
        first=report(self.user,self.key,AS_OF,cached_only=True,days=90)
        self.assertEqual((first["not_cached"],first["computed"]),(1,0))
        self.assertFalse(ActivityQualityCache.objects.exists())
        after=report(self.user,self.key,AS_OF,write_cache=True,days=90)
        self.assertEqual((after["readable"],after["computed"],after["failed"]),(1,1,0))
        w=after["windows"]["7"]
        self.assertEqual(w["activity_rows"],2)
        self.assertEqual(w["tss_recorded_ftp_scenario"]["sum"],100)
        self.assertEqual(w["tss_dated_ftp_scenario"]["sum"],64)
        self.assertEqual(w["trimp_recorded_hrmax_scenario"]["sum"],180)
        self.assertEqual(w["observed_work_kj"],720)
        self.assertEqual(w["srpe_reported"]["sum"],420)
        self.assertEqual(w["verified_calendar_days"],0)
        self.assertIsNone(w["ctl_atl_tsb"])
        self.assertFalse(after["historical_calibration_confirmed"])
        self.assertEqual(len(w["power_curves_by_metadata_candidate"]),1)
        review=after["performance_review"]
        self.assertEqual(review["references"]["ftp"]["watts"],250)
        self.assertEqual(review["critical_power"]["cp_w"],None)
        self.assertFalse(review["automatic_reference_update"])
        with patch("training.archived_quality.read_series_row",side_effect=AssertionError("no raw decoding")):
            cached=report(self.user,self.key,AS_OF,cached_only=True,days=90)
        self.assertEqual(cached["cache_hits"],1)
        self.assertEqual(cached["windows"],after["windows"])
        self.assertEqual(ActivityQualityCache.objects.count(),1)

    def test_overlap_excludes_both_and_future_ftp_is_not_used(self):
        self.add(self.user)
        self.add(self.user,"b"*64,offset=300)
        FTPRecord.objects.create(user=self.user,date=date(2026,1,16),watts=250)
        w=report(self.user,self.key,AS_OF,days=90)["windows"]["7"]
        self.assertEqual(w["qualified_nonoverlapping"],0)
        self.assertIsNone(w["tss_recorded_ftp_scenario"]["sum"])
        self.assertIsNone(w["tss_dated_ftp_scenario"]["sum"])

    def test_no_consent(self):
        with self.assertRaises(CommandError):
            call_command("audit_physiology_load",username=self.user.username)
