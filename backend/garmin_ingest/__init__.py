from .normalize import decode,project,project_runs
from .store import Store
from .sync import sync_window

def project_linked(store,expected_user_id,activity_id,expected_fit_sha256,**kwargs):
    """Match the backend activity digest before promoting a stored temporal record."""
    from cycling_engine.metrics import InputError
    row=store.get(expected_user_id,activity_id)
    if row is None:raise InputError("activity not found for owner")
    if row["series"]["fit_sha256"]!=expected_fit_sha256:raise InputError("backend FIT digest mismatch")
    return project(row["series"],activity_id,**kwargs)
