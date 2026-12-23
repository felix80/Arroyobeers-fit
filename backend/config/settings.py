from pathlib import Path
import os
from django.core.exceptions import ImproperlyConfigured
BASE_DIR = Path(__file__).resolve().parent.parent
DEBUG = os.getenv("DJANGO_DEBUG", "0") == "1"
GARMIN_RECOVERY_ENABLED = os.getenv("DJANGO_GARMIN_RECOVERY_ENABLED", "0") == "1"
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if DEBUG: SECRET_KEY = "local-development-only-do-not-deploy"
    else: raise ImproperlyConfigured("Set DJANGO_SECRET_KEY")
ALLOWED_HOSTS = os.getenv("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
PUBLIC_API_ONLY = os.getenv("DJANGO_PUBLIC_API", "0") == "1"
if PUBLIC_API_ONLY and (DEBUG or "*" in ALLOWED_HOSTS or any(not h or h.startswith(".") for h in ALLOWED_HOSTS)):
    raise ImproperlyConfigured("Public API requires DEBUG=0 and explicit allowed hosts")
INSTALLED_APPS = ["django.contrib.admin","django.contrib.auth","django.contrib.contenttypes","django.contrib.sessions","django.contrib.messages","django.contrib.staticfiles","rest_framework","rest_framework.authtoken","training"]
MIDDLEWARE = ["django.middleware.security.SecurityMiddleware","training.public_api.PublicAPIMiddleware","django.contrib.sessions.middleware.SessionMiddleware","django.middleware.common.CommonMiddleware","django.middleware.csrf.CsrfViewMiddleware","django.contrib.auth.middleware.AuthenticationMiddleware","django.contrib.messages.middleware.MessageMiddleware","django.middleware.clickjacking.XFrameOptionsMiddleware"]
ROOT_URLCONF = "config.urls"
TEMPLATES = [{"BACKEND":"django.template.backends.django.DjangoTemplates","DIRS":[],"APP_DIRS":True,"OPTIONS":{"context_processors":["django.template.context_processors.request","django.contrib.auth.context_processors.auth","django.contrib.messages.context_processors.messages"]}}]
WSGI_APPLICATION = "config.wsgi.application"
if os.getenv("POSTGRES_HOST"):
    DATABASES = {"default":{"ENGINE":"django.db.backends.postgresql","NAME":os.getenv("POSTGRES_DB","ciclismo"),"USER":os.environ["POSTGRES_USER"],"PASSWORD":os.environ["POSTGRES_PASSWORD"],"HOST":os.environ["POSTGRES_HOST"],"PORT":os.getenv("POSTGRES_PORT","5432")}}
else:
    DATABASES = {"default":{"ENGINE":"django.db.backends.sqlite3","NAME":BASE_DIR/"db.sqlite3"}}
AUTH_PASSWORD_VALIDATORS = [{"NAME":"django.contrib.auth.password_validation."+n} for n in ["UserAttributeSimilarityValidator","MinimumLengthValidator","CommonPasswordValidator","NumericPasswordValidator"]]
LANGUAGE_CODE = "es"
TIME_ZONE = "Europe/Madrid"
USE_I18N = True
USE_TZ = True
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR/"staticfiles"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
REST_FRAMEWORK = {"DEFAULT_AUTHENTICATION_CLASSES":["training.authentication.ExpiringTokenAuthentication","rest_framework.authentication.SessionAuthentication"],"DEFAULT_PERMISSION_CLASSES":["rest_framework.permissions.IsAuthenticated"],"DEFAULT_THROTTLE_CLASSES":["rest_framework.throttling.UserRateThrottle"],"DEFAULT_THROTTLE_RATES":{"user":"180/min","login":"8/min","password_change":"5/min"}}
if not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_SSL_REDIRECT = True
    SECURE_HSTS_SECONDS = 3600

if PUBLIC_API_ONLY:
    # Gunicorn determines wsgi.url_scheme from Caddy on 127.0.0.1 only.
    # No Django SECURE_PROXY_SSL_HEADER: do not trust raw client headers.
    REST_FRAMEWORK["DEFAULT_AUTHENTICATION_CLASSES"] = ["training.authentication.ExpiringTokenAuthentication"]
    REST_FRAMEWORK["DEFAULT_RENDERER_CLASSES"] = ["rest_framework.renderers.JSONRenderer"]
    REST_FRAMEWORK["NUM_PROXIES"] = 1
    DATA_UPLOAD_MAX_MEMORY_SIZE = 12 * 1024 * 1024
    FILE_UPLOAD_PERMISSIONS = 0o600

# Research capture is deliberately disabled in existing deployments.
SCIENTIFIC_LEARNING_ENABLED = os.getenv("DJANGO_SCIENTIFIC_LEARNING_ENABLED","0") == "1"
SCIENTIFIC_LEARNING_ARCHIVE_ROOT = os.getenv("DJANGO_SCIENTIFIC_LEARNING_ARCHIVE_ROOT","")
SCIENTIFIC_LEARNING_ANCHOR_ROOT = os.getenv("DJANGO_SCIENTIFIC_LEARNING_ANCHOR_ROOT","")

# Individual Garmin vault; the legacy worker remains unchanged until migration.
GARMIN_INDIVIDUAL_ENABLED = os.getenv("DJANGO_GARMIN_INDIVIDUAL_ENABLED","0") == "1"
GARMIN_INDIVIDUAL_ROOT = os.getenv("DJANGO_GARMIN_INDIVIDUAL_ROOT","")
GARMIN_INDIVIDUAL_KEY_FILE = os.getenv("DJANGO_GARMIN_INDIVIDUAL_KEY_FILE","")

REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]["garmin_individual"] = "30/min"
