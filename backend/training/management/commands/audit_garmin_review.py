"""Offline account-scoped check of the Garmin integration; no network or writes."""
import json
from types import SimpleNamespace
from io import BytesIO
import fitdecode
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand,CommandError
from django.utils import timezone
from training import garmin_credentials as vault,garmin_individual as jobs,garmin_incremental as inc
from training.models import Activity,ActivitySeries,ActivityQualityCache,DeviceCandidateIdentity,Workout
from training.garmin_personal import retry_after_seconds
from training.workout_fit import encode_workout
from training.local_coach import VERSION

class Command(BaseCommand):
    help="Audita sincronización Garmin y FIT de entrenamiento sin modificar datos."
    def add_arguments(self,p):
        p.add_argument("--username",required=True)
        p.add_argument("--consent-own-account",action="store_true")
    def handle(self,*args,**opt):
        if settings.DEBUG or not opt["consent_own_account"]:
            raise CommandError("Requiere entorno privado y confirmación de cuenta propia.")
        try:
            u=vault.owner(get_user_model().objects.get(username=opt["username"]))
            root,key=vault.storage()
            row=vault.own_row(root,key,u)
            j=jobs.own_job(root,key,u)
            from training.garmin_individual_preferences import active
            p=active(root,key,u)
            today=timezone.localdate()
            day=inc.read(root,key,u,row["generation"]) if row else None
            window,gap=inc.recent_days(root,key,u,row["generation"],today) if row else (None,False)
            a=Activity.objects.filter(user=u,source="garmin")
            w=Workout.objects.filter(user=u)
            steps=[{"seconds":60,"target":"open","low":None,"high":None,"intensity":"warmup"},
                   {"seconds":60,"target":"power","low":150,"high":180,"intensity":"active"},
                   {"seconds":60,"target":"heart_rate","low":130,"high":145,"intensity":"active"}]
            synthetic=SimpleNamespace(pk=123,date=today,title="Synthetic",minutes=3,steps=steps,created_at=timezone.now())
            raw,_=encode_workout(synthetic)
            with fitdecode.FitReader(BytesIO(raw),check_crc=fitdecode.CrcCheck.RAISE,error_handling=fitdecode.ErrorHandling.RAISE) as reader:
                msgs=[m for m in reader if isinstance(m,fitdecode.FitDataMessage)]
            controls=(len(msgs)==5 and msgs[1].get_value("num_valid_steps")==3 and msgs[3].get_value("custom_target_power_low")==1150 and
                      msgs[4].get_value("custom_target_heart_rate_high")==245 and retry_after_seconds("120")==120)
            if not controls:raise ValueError()
            report={"version":VERSION,"garmin_connection":vault.safe_status(row)["status"],
                    "periodic_authorized":bool(p and p["periodic"]),"series_capture_authorized":bool(p and p["series"]),
                    "last_completed_enumeration_marker_present":day is not None,"next_recent_window_days":window,"full_history_review_needed":gap,
                    "job_status":j["status"] if j else "idle","retry_pending":bool(j and j.get("retry_at")),
                    "garmin_activity_rows":a.count(),"archived_rows":ActivitySeries.objects.filter(activity__in=a).count(),
                    "quality_cache_rows":ActivityQualityCache.objects.filter(series__activity__in=a).count(),
                    "reviewed_device_identities":DeviceCandidateIdentity.objects.filter(user=u).count(),
                    "workout_rows":w.count(),"workouts_with_explicit_link":w.filter(linked_activity__isnull=False).count(),
                    "synthetic_fit_and_retry_controls":controls,"physical_device_test":False,"direct_upload_enabled":False,
                    "automatic_training_decision":False,"private_data_exported":False,"network_requested":False}
            self.stdout.write(json.dumps(report,indent=2,allow_nan=False))
        except Exception:
            raise CommandError("Auditoría Garmin no completada.") from None
