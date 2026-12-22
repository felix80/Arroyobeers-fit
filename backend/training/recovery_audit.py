"""Private in-memory real-schema pilot for the exact production snapshot window."""
from collections import Counter
from datetime import timedelta
from secrets import token_bytes, token_hex
from types import SimpleNamespace
from garmin_recovery.wellness import fetch_recovery
from .garmin_wellness import STREAMS, _minimal, _encrypt, _decrypt


def audit_recovery(adapter, user_id, as_of, *, consented=False):
    """No personal values, dates of observations or ciphertext leave this function."""
    start = as_of-timedelta(days=28)
    end = as_of-timedelta(days=1)
    raw = fetch_recovery(adapter, user_id, user_id, str(start), str(end), str(as_of),
                         consented=consented)
    minimal = _minimal(raw, as_of)
    days = sorted(minimal["days"])
    sources = {}
    jointly = Counter()
    for name, key in STREAMS.items():
        src = raw["sources"][name]
        observed = [d for d in days if minimal["days"][d].get(name, {}).get("status") == "observed"]
        statuses = Counter(minimal["days"][d].get(name, {}).get("status", "source_unavailable") for d in days)
        if name=="sleep":
            observed=[d for d in observed if minimal["days"][d][name]["metrics"].get("provider_window_confirmed") is True]
        row = {"source_status": src["status"], "parsed_observed_days": src.get("observed_days", 0),
               "retained_usable_days": len(observed), "statuses": dict(statuses),
               "recent_7_usable_days": sum(d in days[-7:] for d in observed),
               "prior_21_usable_days": sum(d in days[:-7] for d in observed)}
        if name == "sleep":
            confirmations = Counter()
            for d in days:
                item = raw["days"][d].get(name, {})
                if item.get("status") == "observed":
                    confirmed = item["metrics"].get("provider_window_confirmed")
                    confirmations["confirmed" if confirmed is True else "unconfirmed" if confirmed is False else "not_reported"] += 1
            row["provider_window_confirmation_counts"] = dict(confirmations)
        sources[name] = row
    for d in days:
        available = [name for name in STREAMS if minimal["days"][d].get(name, {}).get("status") == "observed"
                     and (name!="sleep" or minimal["days"][d][name]["metrics"].get("provider_window_confirmed") is True)]
        jointly["all_three" if len(available)==3 else "partial" if available else "none"] += 1
    # Exercise exactly the storage codec with a disposable key and dummy binding.
    # No production key, consent anchor, database row or file is created.
    key = token_bytes(32)
    dummy = SimpleNamespace(user_id=user_id, generation=token_hex(32),
                            credential_binding=token_hex(32), as_of=as_of)
    dummy.nonce, dummy.ciphertext = _encrypt(dummy, minimal, key, as_of)
    checked = _decrypt(dummy, key) == minimal
    return {"requested_closed_days": len(days), "sources": sources,
            "joint_daily_coverage": dict(jointly),
            "encrypted_roundtrip_in_memory": checked,
            "snapshot_persisted": False, "consent_anchor_modified": False,
            "health_values_exported": False, "device_context_reviewed": False,
            "physiological_validation": False, "automatic_training_decision": False}
