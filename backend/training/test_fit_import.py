"""Generate small synthetic FIT files independently of the importer."""
from datetime import datetime, timezone
import struct
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from rest_framework.test import APIClient
from training.models import Activity

def crc16(data):
    crc = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ (0xA001 if crc & 1 else 0)
    return crc

def sample_fit(*, sport=2, power=True, multisession=False, file_type=4, seconds=3601, records=None, hr_records=None):
    # FIT little-endian definition + data records, session message 18.
    def definition(local, global_id, fields):
        return bytes([0x40+local,0,0])+struct.pack("<HB",global_id,len(fields))+b"".join(bytes(field) for field in fields)
    data = definition(0,0,[(0,1,0)]) + bytes([0,file_type])
    epoch=datetime(1989,12,31,tzinfo=timezone.utc)
    start=int((datetime(2026,1,15,12,tzinfo=timezone.utc)-epoch).total_seconds())
    if records or hr_records:
        records=records or [65535]*len(hr_records)
        hr_records=hr_records or [255]*len(records)
        data += definition(2,20,[(253,4,0x86),(7,2,0x84),(3,1,2)])
        for i,(w,hr) in enumerate(zip(records,hr_records)):
            data += bytes([2])+struct.pack("<IHB",start+i,w,hr)
    fields=[(2,4,0x86),(5,1,0),(6,1,0),(7,4,0x86),(8,4,0x86),(9,4,0x86),(22,2,0x84),(16,1,2),(18,1,2)]
    values=struct.pack("<IBBIIIHBB",start,sport,0,seconds*1000,seconds*1000,2500000,420,145,85)
    if power:
        fields += [(20,2,0x84),(34,2,0x84)]
        values += struct.pack("<HH",190,230)
    data += definition(1,18,fields)+bytes([1])+values
    if multisession:
        data += bytes([1])+values
    header=struct.pack("<BBHI4s",14,0x20,2160,len(data),b".FIT")
    header+=struct.pack("<H",crc16(header))
    body=header+data
    return body+struct.pack("<H",crc16(body))

class FitImportTests(TestCase):
    def setUp(self):
        self.a=get_user_model().objects.create_user("fit_a")
        self.b=get_user_model().objects.create_user("fit_b")
        self.client=APIClient()
        self.client.force_authenticate(self.a)
    def upload(self,raw=None,ftp=None,name="activity.fit"):
        data={"file":SimpleUploadedFile(name,sample_fit() if raw is None else raw)}
        if ftp is not None:
            data["ftp_at_activity"]=ftp
        return self.client.post("/api/activities/import-fit/",data,format="multipart")
    def test_import_summary_and_historical_ftp(self):
        r=self.upload(ftp="230")
        self.assertEqual(r.status_code,201,r.data)
        a=r.json()["activity"]
        self.assertEqual(a["date"],"2026-01-15")
        self.assertEqual(a["source"],"fit")
        self.assertEqual(a["duration_seconds"],3601)
        self.assertEqual(a["distance_km"],25)
        self.assertEqual(a["avg_power"],190)
        self.assertEqual(a["normalized_power"],230)
        self.assertEqual(a["avg_hr"],145)
        self.assertEqual(a["avg_cadence"],85)
        self.assertEqual(a["elevation_m"],420)
        self.assertEqual(a["metrics"]["tss"],100.0)
        self.assertNotIn("file_digest",a)
    def test_no_assumed_ftp_or_power(self):
        r=self.upload(sample_fit(power=False))
        self.assertEqual(r.status_code,201,r.data)
        a=r.json()["activity"]
        self.assertIsNone(a["normalized_power"])
        self.assertIsNone(a["ftp_at_activity"])
        self.assertIsNone(a["metrics"]["tss"])
    def test_duplicate_and_account_isolation(self):
        first=self.upload()
        again=self.upload(name="renamed.fit",ftp="230")
        self.assertEqual(first.status_code,201)
        self.assertEqual(again.status_code,200)
        self.assertFalse(again.json()["created"])
        self.assertIsNone(again.json()["activity"]["ftp_at_activity"])
        self.client.force_authenticate(self.b)
        self.assertEqual(self.client.get("/api/activities/").json(),[])
        self.assertEqual(self.upload().status_code,201)
        self.assertEqual(Activity.objects.count(),2)
    def test_invalid_files_and_ftp(self):
        bad=bytearray(sample_fit())
        bad[-1]^=1
        unexpected=bytearray(sample_fit())
        unexpected[23]=76  # Invalid FIT architecture/reserved field, valid file CRC.
        unexpected[-2:]=struct.pack("<H",crc16(unexpected[:-2]))
        for raw in [b"invalid",bytes(bad),bytes(unexpected),sample_fit(sport=1),sample_fit(multisession=True),sample_fit(file_type=5)]:
            self.assertEqual(self.upload(raw).status_code,400)
        self.assertEqual(self.upload(ftp="0").status_code,400)
        self.assertEqual(self.upload(name="bad.zip").status_code,400)
        self.assertEqual(Activity.objects.count(),0)
    def test_imported_measurements_immutable(self):
        r=self.upload()
        pk=r.json()["activity"]["id"]
        path=f"/api/activities/{pk}/"
        self.assertEqual(self.client.patch(path,{"minutes":5},format="json").status_code,400)
        fixed=self.client.patch(path,{"ftp_at_activity":230},format="json")
        self.assertEqual(fixed.status_code,200)
        self.assertEqual(fixed.json()["metrics"]["tss"],100.0)
    def test_requires_authentication(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.upload().status_code,401)
