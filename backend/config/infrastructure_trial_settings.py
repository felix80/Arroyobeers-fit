"""Private, disposable public-API benchmark settings. No live database or vault."""
import os
from pathlib import Path
from django.core.exceptions import ImproperlyConfigured

root=Path(os.environ.get("ARROYOBEERS_INFRA_TRIAL_ROOT",""))
if (not root.is_absolute() or root.resolve()!=root or
    not root.name.startswith("arroyobeers-infra-trial-") or not root.is_dir()
    or root.stat().st_uid!=os.getuid() or root.stat().st_mode & 0o077):
    raise ImproperlyConfigured("Infrastructure trial requires a private disposable directory.")

from .settings import *

INFRA_TRIAL_ROOT=root
DATABASES={"default":{"ENGINE":"django.db.backends.sqlite3","NAME":root/"trial.sqlite3"}}
DEBUG=False
PUBLIC_API_ONLY=True
ALLOWED_HOSTS=["testserver"]
# The only transport is a private Unix socket, never a public HTTP listener.
SECURE_SSL_REDIRECT=False
REST_FRAMEWORK["DEFAULT_AUTHENTICATION_CLASSES"]=["training.authentication.ExpiringTokenAuthentication"]
REST_FRAMEWORK["DEFAULT_RENDERER_CLASSES"]=["rest_framework.renderers.JSONRenderer"]
GARMIN_INDIVIDUAL_ENABLED=False
GARMIN_INDIVIDUAL_ROOT=""
GARMIN_INDIVIDUAL_KEY_FILE=""
GARMIN_RECOVERY_ENABLED=False
SCIENTIFIC_LEARNING_ENABLED=False
SCIENTIFIC_LEARNING_ARCHIVE_ROOT=""
SCIENTIFIC_LEARNING_ANCHOR_ROOT=""
