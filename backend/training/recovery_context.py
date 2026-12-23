"""One-time owner-reviewed descriptive recovery comparison, never a decision."""
from cycling_engine import InputError
from cycling_recovery.description import describe
from .garmin_wellness import current_recovery_report
from .daily_review import daily_review


def review_context(user, today, *, comparable_device_context_reviewed=False):
    if type(comparable_device_context_reviewed) is not bool:
        raise InputError("explicit boolean context review required")
    report = current_recovery_report(user, today)
    desc = describe(report, str(today), comparable_device_context_reviewed)
    return {"status": desc["status"], "coverage": desc["coverage"],
            "metrics": desc.get("metrics", {}), "endpoint_status": desc.get("endpoint_status", {}),
            "context_owner_reviewed": comparable_device_context_reviewed,
            "physiological_validation": False, "automatic_training_decision": False,
            "prescription_enabled": False}


def audit_consumer(user, today, *, comparable_device_context_reviewed=False):
    """Report only availability and safe gating, not recovery values or notes."""
    guarded = review_context(user, today)
    reviewed = review_context(user, today, comparable_device_context_reviewed=comparable_device_context_reviewed)
    joint = daily_review(user, today)
    def availability(result):
        return {k: v["comparison_available"] for k, v in result["coverage"].items()}
    review_present = guarded["status"] == "descriptive_only" and joint["recovery"]["status"] == "descriptive_only"
    if not review_present:
        raise InputError("current recovery snapshot unavailable to coach")
    return {"coach_current_snapshot_received": review_present,
            "coverage_matches_authorized_snapshot": joint["recovery"]["coverage"] == guarded["coverage"],
            "default_comparison_available": availability(guarded),
            "owner_reviewed_context": comparable_device_context_reviewed,
            "reviewed_comparison_available": availability(reviewed),
            "daily_review_candidate_absent": joint["candidate"] is None,
            "daily_review_prescription_disabled": not joint["prescription_enabled"],
            "daily_review_automatic_save_disabled": not joint["automatic_save"],
            "daily_review_automatic_decision_disabled": not joint["automatic_training_decision"],
            "schema_review_blocker_present": "recovery_schema_not_verified" in joint["blockers"],
            "context_review_blocker_present": "device_context_not_reviewed" in joint["blockers"],
            "private_recovery_values_exported": False, "physiological_validation": False}
