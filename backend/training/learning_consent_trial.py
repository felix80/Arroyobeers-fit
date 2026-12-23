"""Synthetic account lifecycle on a disposable Django database."""
from datetime import timedelta
from django.db import connection
from django.contrib.auth import get_user_model
from django.utils import timezone
from cycling_engine import InputError
from .learning_consent import grant, revoke, record_load, record_recovery, capture_status, roots, state_path
from .models import ScientificLearningConsent


def blocked(fn):
    try:fn()
    except InputError:return True
    return False


def run_trial():
    User=get_user_model()
    if User.objects.exists() or ScientificLearningConsent.objects.exists():
        raise ValueError("trial must begin empty")
    u=User.objects.create_user(username="synthetic-learning-owner")
    v=User.objects.create_user(username="synthetic-learning-other")
    day=timezone.localdate()-timedelta(days=1)
    def load():
        return record_load(u,day,status="complete",value=60,context="synthetic-duration",calendar_reviewed=True)
    no_consent=blocked(load)
    strict=blocked(lambda:grant(u))
    g=grant(u,explicit_consent=True)
    first=load()
    repeat=load()
    recovery=record_recovery(u,contexts={"sleep":"synthetic-sleep","hrv":"synthetic-hrv","daily":"synthetic-daily"})
    connection.close()
    reopened=capture_status(u)["reviewed_load_days"]==1
    other=blocked(lambda:capture_status(v))
    row=ScientificLearningConsent.objects.get(user=u)
    old={"generation":row.generation,"scope":row.scope}
    revoked=revoke(u,explicit_confirmation=True)
    after=blocked(load)
    # Restore a database row only, not the external state or key.
    ScientificLearningConsent.objects.create(user=u,**old)
    restored=blocked(load)
    revoke(u,explicit_confirmation=True)
    new=grant(u,explicit_consent=True)
    fresh=capture_status(u)["revision_events"]==0 and ScientificLearningConsent.objects.get(user=u).generation!=old["generation"]
    revoke(u,explicit_confirmation=True)
    _,anchor=roots()
    result={"synthetic_only":True,"pre_consent_blocked":no_consent,"explicit_consent_required":strict,
            "consent_granted":g["status"]=="authorized_capture_only","capture_recorded":first["added"]==1,
            "duplicate_not_added":repeat["added"]==0,"recovery_without_authorization_not_captured":recovery["added"]==0,
            "reopened_persistent_capture":reopened,"other_owner_blocked":other,
            "key_removed_on_revoke":revoked["live_key_removed"],"revoked_capture_blocked":after,
            "restored_consent_row_blocked":restored,"new_generation_empty":fresh,
            "final_consent_rows":ScientificLearningConsent.objects.count(),
            "final_live_key_absent":not state_path(anchor,u.pk).exists(),
            "actual_account_consent_modified":False,"automatic_training_decision":False,
            "physiological_validation":False}
    if not all(v for k,v in result.items() if k not in ("final_consent_rows","actual_account_consent_modified","automatic_training_decision","physiological_validation")) or result["final_consent_rows"]!=0:
        raise ValueError("trial invariant failed")
    return result
