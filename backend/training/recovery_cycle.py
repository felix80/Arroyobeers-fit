"""Isolated test of the actual consent and encrypted persistence lifecycle."""
from django.db import connection
from django.contrib.auth import get_user_model
from .models import GarminRecoveryConsent
from .garmin_wellness import (grant_recovery, revoke_recovery, sync_recovery,
                              recovery_status, current_recovery_report)


def run_cycle(client_factory, user, cfg, today, *, comparable_device_context_reviewed=False):
    if GarminRecoveryConsent.objects.exists():
        raise ValueError("trial must begin with no consent")
    pre = sync_recovery(None, user, cfg, today)
    granted = grant_recovery(user, today, {"action":"grant_recovery","consent":True,"own_account":True})["status"]
    if pre != "not_consented" or granted != "waiting_sync":
        raise ValueError("unexpected consent lifecycle")
    synced = sync_recovery(client_factory(), user, cfg, today)
    if synced != "collected":
        raise ValueError("snapshot not collected")
    row = GarminRecoveryConsent.objects.get(user=user)
    backup = {f: getattr(row, f) for f in ("credential_binding", "generation", "as_of", "nonce", "ciphertext")}
    ciphertext_present = bool(row.ciphertext and row.nonce) and b"sleep_seconds" not in bytes(row.ciphertext)
    connection.close()  # Reopen through an actual DB query on file-backed SQLite.
    report = recovery_status(user, today)
    reopened = (report["status"] == "observations" and current_recovery_report(user, today) is not None)
    if not reopened:
        raise ValueError("snapshot not readable after reopen")
    from .recovery_context import audit_consumer
    coach = audit_consumer(user, today, comparable_device_context_reviewed=comparable_device_context_reviewed)
    idempotent = sync_recovery(None, user, cfg, today) == "already_current"
    other = get_user_model().objects.create_user(username="isolated-other-not-owner")
    isolated = current_recovery_report(other, today) is None and "recent" not in recovery_status(other, today)
    revoke_recovery(user, {"action":"revoke_recovery","confirm":True})
    revoked = not GarminRecoveryConsent.objects.filter(user=user).exists() and current_recovery_report(user, today) is None
    # Deliberately restore only the old database row, never its revoked external anchor.
    GarminRecoveryConsent.objects.create(user=user, **backup)
    restore_status = recovery_status(user, today)["status"]
    restore_blocked = restore_status == "consent_anchor_missing" and current_recovery_report(user, today) is None
    revoke_recovery(user, {"action":"revoke_recovery","confirm":True})
    return {"coach_recovery_review": coach, "pre_consent_blocked": pre == "not_consented", "grant_status": granted,
            "sync_status": synced, "encrypted_snapshot_present": ciphertext_present,
            "snapshot_readable_after_connection_reopen": reopened,
            "coverage": report["coverage"], "sources": report["sources"],
            "same_day_repeat_no_network": idempotent, "other_user_isolated": isolated,
            "revoked": revoked, "restored_revoked_row_blocked": restore_blocked,
            "final_consent_rows": GarminRecoveryConsent.objects.count(),
            "private_health_values_exported": False, "automatic_training_decision": False}
