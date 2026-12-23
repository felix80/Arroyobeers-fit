import json
from contextlib import contextmanager
from datetime import date
from io import StringIO
from unittest.mock import patch, MagicMock
from django.contrib.auth import get_user_model
from django.core.management import call_command, CommandError
from django.test import TestCase, override_settings

@contextmanager
def locked(*args, **kwargs):
    yield True

@override_settings(DEBUG=False)
class CalibrationCommandTests(TestCase):
    def setUp(self):
        self.owner=get_user_model().objects.create_user("test_owner")
        self.args={"as_of":"2026-12-20","ftp_reference":230.0,"hrmax_reference":195.0}
        self.stdout=StringIO()
        self.stderr=StringIO()

    def run_audit(self,consent=True):
        return call_command("audit_garmin_calibration",**self.args,consent_own_account=consent,stdout=self.stdout,stderr=self.stderr)

    def test_owner_bound_and_no_writes(self):
        target="training.management.commands.audit_garmin_calibration"
        with patch(target+".GarminQueue",return_value=MagicMock()),patch(target+".lock",locked),patch(target+".load_config",return_value={"username":self.owner.username,"api_key":"test-key"}),patch(target+".PersonalAPI") as client,patch(target+".timezone.localdate",return_value=date(2026,12,21)),patch(target+".run_live",return_value={"private_activity_rows_exported":False}) as run:
            self.run_audit()
            client.return_value.authenticate.assert_called_once()
            run.assert_called_once_with(client.return_value,self.owner.pk,self.owner.pk,"2026-12-20","Europe/Madrid",230.0,195.0,consented=True,include_config_timeline=False)
        self.assertEqual(json.loads(self.stdout.getvalue()),{"private_activity_rows_exported":False})
        self.assertNotIn("test-key",self.stdout.getvalue())

    def test_requires_consent_before_config_or_network(self):
        with patch("training.management.commands.audit_garmin_calibration.load_config") as cfg:
            with self.assertRaises(CommandError):self.run_audit(False)
            cfg.assert_not_called()

    def test_failed_auth_does_not_expose_exception(self):
        target="training.management.commands.audit_garmin_calibration"
        with patch(target+".GarminQueue",return_value=MagicMock()),patch(target+".lock",locked),patch(target+".load_config",return_value={"username":self.owner.username,"api_key":"test-key"}),patch(target+".PersonalAPI") as client,patch(target+".timezone.localdate",return_value=date(2026,12,21)),patch(target+".run_live") as run:
            client.return_value.authenticate.side_effect=ValueError("private secret")
            with self.assertRaises(CommandError) as err:self.run_audit()
            self.assertNotIn("private secret",str(err.exception))
            run.assert_not_called()
