from pathlib import Path
import os
from datetime import timedelta
from dotenv import load_dotenv
BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")
DEBUG = os.getenv("DEBUG", "true").lower() == "true"
SECRET_KEY = os.getenv("SECRET_KEY", "local-development-change-this-key-91f0e8a291b976f4")
if not DEBUG and SECRET_KEY.startswith("local-development"): 
    raise RuntimeError("Set a strong SECRET_KEY for production")
ALLOWED_HOSTS = os.getenv("ALLOWED_HOSTS","localhost,127.0.0.1").split(",")
INSTALLED_APPS = ["django.contrib.admin","django.contrib.auth","django.contrib.contenttypes","django.contrib.sessions","django.contrib.messages","django.contrib.staticfiles","corsheaders","rest_framework","rest_framework_simplejwt.token_blacklist","drf_spectacular","tracker"]
MIDDLEWARE = ["django.middleware.security.SecurityMiddleware","corsheaders.middleware.CorsMiddleware","django.contrib.sessions.middleware.SessionMiddleware","django.middleware.common.CommonMiddleware","django.middleware.csrf.CsrfViewMiddleware","django.contrib.auth.middleware.AuthenticationMiddleware","django.contrib.messages.middleware.MessageMiddleware","django.middleware.clickjacking.XFrameOptionsMiddleware"]
ROOT_URLCONF = "config.urls"
TEMPLATES = [{"BACKEND":"django.template.backends.django.DjangoTemplates","APP_DIRS":True,"OPTIONS":{"context_processors":["django.template.context_processors.request","django.contrib.auth.context_processors.auth","django.contrib.messages.context_processors.messages"]}}]
WSGI_APPLICATION = "config.wsgi.application"
DATABASES = {"default":{"ENGINE":"django.db.backends.sqlite3","NAME":BASE_DIR/"db.sqlite3"}}
if os.getenv("DB_HOST"):
    DATABASES = {"default":{"ENGINE":"django.db.backends.postgresql","NAME":os.getenv("DB_NAME","expense_tracker"),"USER":os.getenv("DB_USER","expense"),"PASSWORD":os.environ["DB_PASSWORD"],"HOST":os.environ["DB_HOST"],"PORT":os.getenv("DB_PORT","5432")}}
AUTH_PASSWORD_VALIDATORS = [{"NAME":"django.contrib.auth.password_validation."+name} for name in ["UserAttributeSimilarityValidator","MinimumLengthValidator","CommonPasswordValidator","NumericPasswordValidator"]]
LANGUAGE_CODE = "en-us"
TIME_ZONE = os.getenv("TIME_ZONE","Asia/Kolkata")
USE_I18N = True
USE_TZ = True
STATIC_URL = "/static/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
CORS_ALLOWED_ORIGINS = os.getenv("CORS_ALLOWED_ORIGINS","http://localhost:5173,http://127.0.0.1:5173").split(",")
REST_FRAMEWORK = {"DEFAULT_AUTHENTICATION_CLASSES":["rest_framework_simplejwt.authentication.JWTAuthentication"],"DEFAULT_PERMISSION_CLASSES":["rest_framework.permissions.IsAuthenticated"],"DEFAULT_PAGINATION_CLASS":"rest_framework.pagination.PageNumberPagination","PAGE_SIZE":20,"DEFAULT_SCHEMA_CLASS":"drf_spectacular.openapi.AutoSchema","DEFAULT_THROTTLE_RATES":{"auth":"15/min"}}
SIMPLE_JWT = {"ACCESS_TOKEN_LIFETIME":timedelta(minutes=20),"REFRESH_TOKEN_LIFETIME":timedelta(days=7),"ROTATE_REFRESH_TOKENS":True,"BLACKLIST_AFTER_ROTATION":True,"CHECK_REVOKE_TOKEN":True}
SPECTACULAR_SETTINGS = {"TITLE":"Pennywise API","VERSION":"1.0.0","SERVE_PERMISSIONS":["rest_framework.permissions.AllowAny"]}
EMAIL_BACKEND = os.getenv("EMAIL_BACKEND","django.core.mail.backends.console.EmailBackend")
DEFAULT_FROM_EMAIL = os.getenv("DEFAULT_FROM_EMAIL","no-reply@example.com")
EMAIL_HOST = os.getenv("EMAIL_HOST","localhost")
EMAIL_PORT = int(os.getenv("EMAIL_PORT","587"))
EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER","")
EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD","")
EMAIL_USE_TLS = os.getenv("EMAIL_USE_TLS","true").lower()=="true"
FRONTEND_URL = os.getenv("FRONTEND_URL","http://localhost:5173")
DATA_UPLOAD_MAX_MEMORY_SIZE = 30 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024
LOGGING = {"version":1,"disable_existing_loggers":False,"handlers":{"console":{"class":"logging.StreamHandler"}},"root":{"handlers":["console"],"level":"INFO"}}
SPECTACULAR_SETTINGS["ENUM_NAME_OVERRIDES"] = {
    "TransactionTypeEnum": "tracker.models.TYPE",
    "PaymentMethodEnum": "tracker.models.PAYMENT",
    "CurrencyEnum": "tracker.models.CURRENCIES",
    "AccountTypeEnum": ["Bank", "Cash", "Wallet", "Credit Card"],
}

STATIC_ROOT = BASE_DIR / "staticfiles"

if not DEBUG:

    if "whitenoise.middleware.WhiteNoiseMiddleware" not in MIDDLEWARE:
        MIDDLEWARE.insert(
            1,
            "whitenoise.middleware.WhiteNoiseMiddleware"
        )

    render_host = os.getenv("RENDER_EXTERNAL_HOSTNAME")

    if render_host and render_host not in ALLOWED_HOSTS:
        ALLOWED_HOSTS.append(render_host)

    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    X_FRAME_OPTIONS = "DENY"

    if not os.getenv("DB_HOST"):
        raise RuntimeError("Production database is not configured")

    DATABASES["default"]["OPTIONS"] = {
        "sslmode": "require"
    }