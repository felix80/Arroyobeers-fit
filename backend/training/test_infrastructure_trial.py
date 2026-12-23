from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase
from unittest.mock import patch


class InfrastructureTrialGuards(SimpleTestCase):
    def test_requires_explicit_synthetic_mode_and_isolation(self):
        with patch("training.management.commands.trial_infrastructure.run_trial") as trial:
            with self.assertRaises(CommandError):
                call_command("trial_infrastructure")
            with self.assertRaises(CommandError):
                call_command("trial_infrastructure","--synthetic-only","--isolated-worker")
            trial.assert_not_called()
