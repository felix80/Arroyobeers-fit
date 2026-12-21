"""Audit prerequisites, not reconstruct past availability or fit a real model."""
from collections import Counter
from datetime import timedelta
from django.utils import timezone
from cycling_learning import evaluate_individual
from cycling_learning.model import MAX_HISTORY, MIN_TRAIN, MIN_TEST, VERSION
from cycling_learning.simulation import fixture
from .models import Activity, ActivitySeries, ScientificPlanBaseline
from .garmin_wellness import current_recovery_report
from cycling_longitudinal.pilot import CHANNELS, metric


def synthetic_controls():
    """Run the actual estimator, with fictitious owners and outcomes only."""
    checks={}
    for kind in ("signal","noise","constant","short"):
        p=fixture(0,"signal" if kind=="short" else kind,n=45 if kind=="short" else 180)
        r=evaluate_individual(p,1,training_owner_id=1,consented=True)
        checks[kind]={"status":r["status"],
                      "beats_all_baselines":bool((r["validation"] or {}).get("better_than_all_baselines_under_operational_rule")),
                      "estimate_available":r["experimental_estimate"] is not None}
        if r["automatic_training_decision"] or r["physiological_validation"]:
            raise ValueError("unexpected enabled decision")
    p=fixture(0)
    p["origin"]="historical_reconstructed"
    r=evaluate_individual(p,1,training_owner_id=1,consented=True)
    historical_blocked=r["experimental_estimate"] is None
    if not historical_blocked or not checks["signal"]["estimate_available"] or any(checks[k]["estimate_available"] for k in ("noise","constant","short")):
        raise ValueError("synthetic control failure")
    return {"synthetic_only":True,"checks":checks,"historical_reconstruction_estimate_blocked":historical_blocked}


def audit_learning(user,as_of):
    """Metadata coverage is an upper bound; no observed day is declared complete."""
    first=as_of-timedelta(days=MAX_HISTORY)
    days=[first+timedelta(days=i) for i in range(MAX_HISTORY)]
    activities=Activity.objects.filter(user=user,date__gte=first,date__lt=as_of).exclude(source="demo")
    totals=Counter(activities.values_list("date",flat=True))
    archived=Counter()
    available={}
    archive_time_invalid=0
    captured_after_activity_day=0
    for d,captured,digest,source_digest in ActivitySeries.objects.filter(activity__in=activities).values_list(
            "activity__date","captured_at","activity__file_digest","source_digest"):
        if not digest or digest!=source_digest:
            continue
        capture_day=timezone.localdate(captured)
        if capture_day>as_of:
            archive_time_invalid+=1
            continue
        archived[d]+=1
        captured_after_activity_day+=capture_day>d
        # The day after the local capture date is conservative for date-only
        # origins; do not treat same-day archive creation as morning availability.
        known=max(d,capture_day)+timedelta(days=1)
        available[d]=max(available.get(d,known),known)
    all_archived={d for d in totals if archived[d]==totals[d]}
    origins=[first+timedelta(days=i) for i in range(28,MAX_HISTORY+1)]
    possible_observed=0
    possible_archive_time=0
    for origin in origins:
        prior=[origin-timedelta(days=i) for i in range(1,29)]
        if all(d in all_archived for d in prior):
            possible_observed+=1
            if all(available[d]<=origin for d in prior):
                possible_archive_time+=1
    # Current authorized rolling snapshot only; neither historical snapshot
    # availability nor clinical comparability can be inferred from this.
    recovery=current_recovery_report(user,as_of)
    wellness={s:0 for s in CHANNELS}
    if recovery is not None:
        for d,row in recovery["days"].items():
            if first.isoformat()<=d<as_of.isoformat():
                for s in CHANNELS:
                    wellness[s]+=metric(row.get(s,{}),s) is not None
    return {"learning_version":VERSION,"closed_days":MAX_HISTORY,
            "activity_metadata":{"recorded_activities":sum(totals.values()),"recorded_days":len(totals),
                                 "days_without_record_not_verified_rest":len(days)-len(totals),
                                 "days_all_recorded_activity_rows_have_matching_archive":len(all_archived),
                                 "matching_archived_activities":sum(archived.values()),
                                 "archived_after_activity_day":captured_after_activity_day,
                                 "archive_capture_after_as_of":archive_time_invalid,
                                 "metadata_only_not_integrity_or_calendar_verification":True},
            "potential_28_day_origins":{"all_days_have_recorded_and_archived_activity":possible_observed,
                                        "also_meet_conservative_capture_date":possible_archive_time,
                                        "verified_load_origins":0},
            "recovery":{"current_authorized_snapshot_available":recovery is not None,
                        "usable_days_in_current_snapshot":wellness,"point_in_time_outcome_archive_available":False},
            "prospective_weekly_baseline_rows":ScientificPlanBaseline.objects.filter(superseded_at__isnull=True,user=user,week_start__lt=as_of).count(),
            "model_operational_minima":{"training_observations":MIN_TRAIN,"test_observations":MIN_TEST,"prior_load_days":28},
            "synthetic_controls":synthetic_controls(),
            "blockers":["no_verified_daily_load_calendar","no_persistent_point_in_time_outcome_archive",
                        "learning_context_comparability_not_verified","no_individual_prospective_learning_consent"],
            "real_model_fitted":False,"real_prediction_emitted":False,"learning_update":False,
            "automatic_training_decision":False,"physiological_validation":False,
            "private_rows_or_health_values_exported":False}
