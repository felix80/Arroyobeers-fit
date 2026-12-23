import json
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch,Mock
from zipfile import ZipFile
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.utils import timezone
from datetime import date
from training.models import Activity
from training.fit_import import decode_activity
from training.test_fit_import import sample_fit
from training.garmin_personal import PersonalAPI,GarminError,unpack_fit,load_config,sync

def zipped(raw,second=False):
    stream=BytesIO()
    with ZipFile(stream,"w") as archive:
        archive.writestr("example.fit",raw)
        if second: archive.writestr("other.fit",raw)
    return stream.getvalue()

class FakeGarmin:
    def __init__(self,records,raw):
        self.records=records
        self.raw=raw
        self.downloaded=[]
    def search(self,start,end,offset,limit):
        return self.records[offset:offset+limit]
    def download(self,identity):
        self.downloaded.append(identity)
        return self.raw

class GarminTests(TestCase):
    def setUp(self):
        self.a=get_user_model().objects.create_user("test_a")
        self.b=get_user_model().objects.create_user("test_b")
        self.raw=sample_fit()
        self.list=[{"activityId":123,"activityName":"MTB de ejemplo"}]
        # The fixture has a fixed date; freeze the import window across calendar years.
        self.clock=patch("training.garmin_personal.timezone.localdate",side_effect=lambda value=None: date(2026,1,15) if value is None else value.date())
        self.clock.start()
        self.addCleanup(self.clock.stop)
    def test_zip_and_plain_fit(self):
        self.assertEqual(unpack_fit(zipped(self.raw)),self.raw)
        self.assertEqual(unpack_fit(self.raw),self.raw)
        for raw in [b"invalid",zipped(self.raw,True),zipped(b"x"*(10*1024*1024+1))]:
            with self.assertRaises(GarminError): unpack_fit(raw)
    def test_auth_and_search_contract(self):
        c=PersonalAPI("GCDC_test_key_only_not_real")
        with patch.object(c,"_fetch",side_effect=[b"aaa.bbb.ccc",json.dumps(self.list).encode()]) as f:
            self.assertEqual(c.search(date(2026,1,1),date(2026,1,15),0),self.list)
            self.assertEqual(f.call_args_list[0].kwargs["authorization"],"ApiKey GCDC_test_key_only_not_real")
            self.assertEqual(f.call_args_list[1].kwargs["authorization"],"Bearer aaa.bbb.ccc")
            self.assertIn("activityType=cycling",f.call_args_list[1].args[0])
    def test_download_contract(self):
        c=PersonalAPI("GCDC_test_key_only_not_real")
        with patch.object(c,"_get",return_value=zipped(self.raw)) as f:
            self.assertEqual(c.download(123),self.raw)
            self.assertTrue(f.call_args.args[0].endswith("/123"))
        with self.assertRaises(GarminError): c.download("../../secret")
    def test_sync_and_dedupe(self):
        c=FakeGarmin(self.list,self.raw)
        r=sync(c,self.a,14)
        self.assertEqual(r["imported"],1)
        a=Activity.objects.get(user=self.a)
        self.assertEqual(a.source,"garmin")
        self.assertEqual(a.garmin_activity_id,"123")
        self.assertEqual(a.normalized_power,230)
        self.assertIsNone(a.ftp_at_activity)
        self.assertEqual(sync(c,self.a,14)["existing"],1)
        self.assertEqual(c.downloaded,["123"])
        self.assertEqual(sync(c,self.b,14)["imported"],1)
    def test_link_previous_fit(self):
        a=Activity.objects.create(user=self.a,ftp_at_activity=230,**decode_activity(self.raw))
        self.assertEqual(sync(FakeGarmin(self.list,self.raw),self.a,14)["linked"],1)
        a.refresh_from_db()
        self.assertEqual(a.ftp_at_activity,230)
        self.assertEqual(a.garmin_activity_id,"123")
        self.assertEqual(Activity.objects.filter(user=self.a).count(),1)
    def test_other_sport_or_bad_fit(self):
        c=FakeGarmin(self.list,sample_fit(sport=1))
        self.assertEqual(sync(c,self.a,14)["skipped"],1)
        self.assertEqual(Activity.objects.count(),0)
    def test_private_config(self):
        with TemporaryDirectory() as d:
            f=Path(d)/"config"
            f.write_text(json.dumps({"username":"test_a","api_key":"GCDC_test_key_only_not_real"}))
            f.chmod(0o644)
            with self.assertRaises(GarminError): load_config(f)
            f.chmod(0o600)
            self.assertEqual(load_config(f)["username"],"test_a")
    @override_settings(DEBUG=True)
    def test_commands_refuse_debug(self):
        for command,args in [("sync_garmin_personal",[]),("configure_garmin_personal",["test_a"])]:
            with self.assertRaises(CommandError): call_command(command,*args)

    def test_complete_history_no_date_filter_and_pages(self):
        c=PersonalAPI("GCDC_test_key_only_not_real")
        with patch.object(c,"_get",return_value=b"[]") as f:
            c.search(None,None,0)
            self.assertNotIn("startDate",f.call_args.args[0])
            self.assertNotIn("endDate",f.call_args.args[0])
            self.assertIn("activityType=cycling",f.call_args.args[0])
        records=[{"activityId":i,"activityName":f"Ciclismo {i}"} for i in range(1,24)]
        # Old records outside the normal 14 day window, plus pagination beyond one page.
        for item in records:
            Activity.objects.create(user=self.a,garmin_activity_id=str(item["activityId"]),source="garmin",title="Antigua",date=date(2010,1,1),minutes=60)
        c=FakeGarmin(records,self.raw)
        result=sync(c,self.a,days=None,max_pages=1)
        self.assertEqual(result["existing"],23)
        self.assertEqual(c.downloaded,[])
        c=FakeGarmin([{"activityId":999,"activityName":"Más antigua"}],self.raw)
        with patch("training.garmin_personal.timezone.localdate",return_value=date(2026,12,19)):
            self.assertEqual(sync(c,self.a,days=None)["imported"],1)
        self.assertEqual(sync(c,self.a,days=None)["existing"],1)

    def test_download_gone_or_invalid_does_not_stop_next_id(self):
        from training.garmin_personal import GarminHTTPError,GarminFileError
        c=FakeGarmin([{"activityId":i} for i in (1,2,3)],self.raw)
        def download(i):
            if i=="1":raise GarminHTTPError(404)
            if i=="2":raise GarminFileError("invalid")
            return self.raw
        c.download=download
        r=sync(c,self.a,14)
        self.assertEqual(r["skipped"],2)
        self.assertEqual(r["imported"],1)
        self.assertEqual(Activity.objects.get(user=self.a).garmin_activity_id,"3")

    def test_retry_after_parsing(self):
        from training.garmin_personal import retry_after_seconds
        from datetime import datetime,timezone
        self.assertEqual(retry_after_seconds("120"),120)
        self.assertEqual(retry_after_seconds("999999999999"),86401)
        self.assertEqual(retry_after_seconds("Thu, 01 Jan 2026 00:01:00 GMT",datetime(2026,1,1,tzinfo=timezone.utc)),61)
        self.assertIsNone(retry_after_seconds("arbitrary"))
