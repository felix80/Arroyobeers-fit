"""Aggregate account readiness plus independent synthetic controls; no real fit."""
import json
from datetime import timedelta
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db.models import F
from django.utils import timezone
from cycling_validation.controls import run
from cycling_prospective.pilot import PROTOCOL
from training.local_coach import VERSION
from training.models import (Activity, ActivitySeries, ActivityQualityCache, DeviceCandidateIdentity,
    FTPRecord, HRThresholdRecord, Workout, Wellbeing, ScientificPlanBaseline,
    ScientificLearningConsent, GarminRecoveryConsent)

def readiness(user, today):
    activities=Activity.objects.filter(user=user,date__lt=today).exclude(source="demo")
    archives=ActivitySeries.objects.filter(activity__in=activities)
    matching=archives.filter(source_digest=F("activity__file_digest")).exclude(source_digest="")
    window=activities.filter(date__gte=today-timedelta(days=28))
    workouts=Workout.objects.filter(user=user,date__lt=today)
    days=window.values("date").distinct().order_by().count()
    return {
        "closed_activity_rows":activities.count(),
        "archived_rows":archives.count(),
        "matching_archive_metadata_rows":matching.count(),
        "quality_cache_rows":ActivityQualityCache.objects.filter(series__in=matching).count(),
        "last_28_closed_days_with_activity":days,
        "last_28_days_without_record_not_verified_rest":28-days,
        "reviewed_sensor_candidate_rows":DeviceCandidateIdentity.objects.filter(user=user).count(),
        "dated_ftp_rows":FTPRecord.objects.filter(user=user,date__lte=today).count(),
        "dated_hr_threshold_rows":HRThresholdRecord.objects.filter(user=user,date__lte=today).count(),
        "closed_workout_rows":workouts.count(),
        "closed_workouts_linked_to_own_activity":workouts.filter(linked_activity__user=user).count(),
        "linked_completed_workouts_with_reported_rpe_and_duration":workouts.filter(
            linked_activity__user=user,completed=True,rpe__isnull=False,actual_minutes__isnull=False).count(),
        "subjective_days_last_28":Wellbeing.objects.filter(user=user,date__gte=today-timedelta(days=28),date__lt=today).count(),
        "prospective_weekly_reference_rows":ScientificPlanBaseline.objects.filter(user=user,week_start__lt=today).count(),
        "learning_server_enabled":bool(settings.SCIENTIFIC_LEARNING_ENABLED),
        "learning_consent_row_present_not_authorization":ScientificLearningConsent.objects.filter(user=user).exists(),
        "recovery_consent_row_present_not_authorization":GarminRecoveryConsent.objects.filter(user=user).exists(),
        "prospective_archive_not_opened":True,
        "calendar_and_sensor_attribution_not_verified_by_counts":True,
    }

class Command(BaseCommand):
    help="Control matemático, temporal y sintético; disponibilidad del piloto de la cuenta propia, solo metadatos."
    def add_arguments(self, parser):
        parser.add_argument("--username", required=True)
        parser.add_argument("--consent-own-account",action="store_true")
    def handle(self,*args,**opt):
        if settings.DEBUG or not opt["consent_own_account"]:
            raise CommandError("Requiere entorno privado y confirmación de cuenta propia.")
        try:
            u=get_user_model().objects.get(username=opt["username"],is_active=True,is_superuser=False)
            if u.username.lower()=="demo": raise ValueError()
            synthetic=run()
            cases=synthetic.pop("synthetic_cases")
            # Full individual synthetic metrics stay available via the standalone suite.
            groups={}
            for c in cases:
                g=groups.setdefault(c["scenario"],{"cases":0,"estimates":0,"candidate_origins":0,"scored_origins":0})
                g["cases"]+=1;g["estimates"]+=int(c["estimate_available"])
                g["candidate_origins"]+=c["candidate_origins"];g["scored_origins"]+=c["scored_origins"]
            synthetic["scenarios"]=groups
            report={"version":VERSION,"synthetic":synthetic,"account_readiness":readiness(u,timezone.localdate()),
                    "pilot_protocol":{"version":PROTOCOL["version"],"planned_days":PROTOCOL["days"],
                      "minimum_calendar_matched_fraction":PROTOCOL["minimum_calendar_matched_fraction"],
                      "minimum_relative_mae_improvement":PROTOCOL["minimum_relative_mae_improvement"]},
                    "real_model_fitted":False,"pilot_started":False,"physiological_validation":False,
                    "external_review_completed":False,"automatic_training_decision":False,
                    "private_values_exported":False,"data_modified":False,"network_requested":False}
            self.stdout.write(json.dumps(report,indent=2,allow_nan=False))
        except Exception:
            raise CommandError("Auditoría de validación no completada; no se muestran datos privados.") from None
