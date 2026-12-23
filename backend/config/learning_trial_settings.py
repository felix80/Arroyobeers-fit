"""One-shot private synthetic learning trial, not service settings."""
import os
import stat
from pathlib import Path
from django.core.exceptions import ImproperlyConfigured
from .settings import *

try:
    root=Path(os.environ["ARROYOBEERS_LEARNING_TRIAL_ROOT"])
    info=root.lstat()
    if not root.is_absolute() or not stat.S_ISDIR(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode&0o077:
        raise ValueError()
    if not root.name.startswith("arroyobeers-learning-consent-trial-") or root.resolve()!=root:
        raise ValueError()
    db=root/"trial.sqlite3"
    if db.exists() or db.is_symlink():
        info=db.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode&0o077 or info.st_nlink!=1:
            raise ValueError()
except (OSError,KeyError,ValueError):
    raise ImproperlyConfigured("Invalid isolated learning trial directory") from None

LEARNING_TRIAL_ROOT=root
DATABASES={"default":{"ENGINE":"django.db.backends.sqlite3","NAME":db}}
GARMIN_RECOVERY_ENABLED=False
SCIENTIFIC_LEARNING_ENABLED=True
SCIENTIFIC_LEARNING_ARCHIVE_ROOT=str(root/"archives")
SCIENTIFIC_LEARNING_ANCHOR_ROOT=str(root/"anchors")
