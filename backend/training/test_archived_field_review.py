from datetime import date
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from training.archived_field_review import review_window
from training.device_audit import alias
from training.models import Activity, ActivitySeries
from training.test_archived_performance import body, A, H

DAY=date(2026,1,15)


class ReviewedFieldTests(TestCase):
    def setUp(self):
        self.u=get_user_model().objects.create_user("test_a")
        self.v=get_user_model().objects.create_user("test_b")
        self.a=self.add(self.u,DAY)
        self.b=body()
        self.b["metadata"]["discipline_candidate"]="indoor"
        for v in self.b["series"]["records"][601:]:
            v["hr_bpm"]=126

    def add(self,user,day,archived=True):
        a=Activity.objects.create(user=user,title="Example",date=day,minutes=1,source="garmin")
        if archived:
            ActivitySeries.objects.create(activity=a,source_digest="x",payload=b"x",plain_bytes=1,stored_bytes=1)
        return a

    def review(self,**kwargs):
        options={"owner_reviewed":True,**kwargs}
        return review_window(self.u,b"x"*32,DAY,1,alias("power",A),alias("hr",H),**options)

    def test_owner_scope_and_ratio_aggregate_opt_in(self):
        self.add(self.v,DAY)
        with patch("training.archived_field_review.read_series",return_value=self.b) as read:
            default=self.review()
            shown=self.review(include_values=True)
        self.assertEqual(read.call_count,2)
        read.assert_called_with(self.u.pk,self.a.pk,b"x"*32)
        self.assertIsNone(default["metrics"])
        self.assertAlmostEqual(shown["metrics"]["ratio_loss_pct"],100*(1-120/126),places=4)
        self.assertFalse(shown["calendar_confirmed"])
        self.assertFalse(shown["sample_source_confirmed"])
        self.assertFalse(shown["physiological_validation"])
        self.assertFalse(shown["learning_update"])
        self.assertNotIn(A,str(shown))

    def test_refuses_unreviewed_or_ambiguous_day(self):
        with patch("training.archived_field_review.read_series",return_value=self.b) as read:
            with self.assertRaises(ValueError):
                self.review(owner_reviewed=False)
            self.add(self.u,DAY,False)
            with self.assertRaises(ValueError):
                self.review()
        read.assert_not_called()

    def test_gap_and_wrong_offset_refused(self):
        with patch("training.archived_field_review.read_series",return_value=self.b):
            with self.assertRaises(ValueError):
                review_window(self.u,b"x"*32,DAY,2,alias("power",A),alias("hr",H),owner_reviewed=True)
        self.b["series"]["records"][600]["hr_bpm"]=None
        with patch("training.archived_field_review.read_series",return_value=self.b):
            with self.assertRaises(ValueError):
                self.review()

    def test_cross_date_archived_overlap_refused(self):
        self.add(self.u,date(2026,1,16))
        with patch("training.archived_field_review.read_series",return_value=self.b):
            with self.assertRaises(ValueError):
                self.review()

    @override_settings(DEBUG=False)
    def test_explicit_attestation_required(self):
        with self.assertRaises(CommandError):
            call_command("review_archived_field_window", "--review-date","2026-01-15",
                         "--session-offset-s","1","--power-candidate",alias("power",A),
                         "--hr-candidate",alias("hr",H),"--consent-own-account")
