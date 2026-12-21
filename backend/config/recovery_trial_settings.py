"""One-shot private SQLite trial settings. Never use as a service."""
import os
import stat
from pathlib import Path
from django.core.exceptions import ImproperlyConfigured
from .settings import *

try:
    root = Path(os.environ["ARROYOBEERS_RECOVERY_TRIAL_ROOT"])
    info = root.lstat()
    if not root.is_absolute() or not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError()
    if not root.name.startswith("arroyobeers-recovery-trial-") or root.resolve() != root:
        raise ValueError()
    db = root / "trial.sqlite3"
    if db.exists() or db.is_symlink():
        info = db.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077 or info.st_nlink != 1:
            raise ValueError()
except (OSError, KeyError, ValueError):
    raise ImproperlyConfigured("Invalid isolated recovery trial directory") from None

RECOVERY_TRIAL_ROOT = root
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": db}}
GARMIN_RECOVERY_ENABLED = True
GARMIN_RECOVERY_KEY_PATH = root / "trial-recovery.key"
