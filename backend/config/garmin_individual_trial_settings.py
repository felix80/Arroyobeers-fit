"""Disposable SQLite and vault settings for the synthetic club benchmark."""
import os
import stat
from pathlib import Path
from django.core.exceptions import ImproperlyConfigured
from .settings import *

try:
    root=Path(os.environ["ARROYOBEERS_INDIVIDUAL_TRIAL_ROOT"])
    info=root.lstat()
    if (not root.is_absolute() or root.resolve()!=root
        or not root.name.startswith("arroyobeers-individual-trial-")
        or not stat.S_ISDIR(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode&0o077):
        raise ValueError()
    db=root/"trial.sqlite3"
    if db.exists() or db.is_symlink():
        info=db.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode&0o077 or info.st_nlink!=1:
            raise ValueError()
except (OSError,ValueError,KeyError):
    raise ImproperlyConfigured("Invalid individual trial directory") from None

INDIVIDUAL_TRIAL_ROOT=root
DATABASES={"default":{"ENGINE":"django.db.backends.sqlite3","NAME":db}}
GARMIN_INDIVIDUAL_ENABLED=True
GARMIN_INDIVIDUAL_ROOT=str(root/"vault")
GARMIN_INDIVIDUAL_KEY_FILE=str(root/"key")
GARMIN_RECOVERY_ENABLED=False
SCIENTIFIC_LEARNING_ENABLED=False
