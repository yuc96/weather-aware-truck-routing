"""Django settings. The domain never imports this module."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR.parent / ".env")
load_dotenv(BASE_DIR / ".env")


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


def _flag(name: str, default: str = "false") -> bool:
    return _env(name, default).strip().lower() in {"1", "true", "yes", "on"}


def _int(name: str, default: int) -> int:
    raw = _env(name, str(default)).strip()
    try:
        return int(raw)
    except ValueError:
        return default


SECRET_KEY = _env("DJANGO_SECRET_KEY", "dev-only-change-me")
DEBUG = _flag("DJANGO_DEBUG", "true")
_hosts = _env("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")
ALLOWED_HOSTS = [host.strip() for host in _hosts.split(",") if host.strip()]

INSTALLED_APPS = [
    "django.contrib.staticfiles",
    "corsheaders",
    "rest_framework",
    "planner",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.middleware.common.CommonMiddleware",
]

ROOT_URLCONF = "spotter.urls"
WSGI_APPLICATION = "spotter.wsgi.application"
ASGI_APPLICATION = "spotter.asgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

SPA_DIR = Path(_env("SPA_DIR", str(BASE_DIR / "spa")))
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATIC_ROOT.mkdir(parents=True, exist_ok=True)
STATICFILES_DIRS = [SPA_DIR] if SPA_DIR.is_dir() else []
STORAGES = {
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedStaticFilesStorage",
    },
}

_cors = _env("CORS_ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
CORS_ALLOWED_ORIGINS = [origin.strip() for origin in _cors.split(",") if origin.strip()]

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.AllowAny"],
    "UNAUTHENTICATED_USER": None,
}

if _flag("BEHIND_PROXY", "true"):
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO"},
}

ROUTING_PROVIDER = _env("ROUTING_PROVIDER", "osrm").strip().lower()
OSRM_BASE_URL = _env("OSRM_BASE_URL", "https://router.project-osrm.org")
ORS_BASE_URL = _env("ORS_BASE_URL", "https://api.openrouteservice.org")
ORS_API_KEY = _env("ORS_API_KEY", "")
PHOTON_BASE_URL = _env("PHOTON_BASE_URL", "https://photon.komoot.io")
NOMINATIM_BASE_URL = _env("NOMINATIM_BASE_URL", "https://nominatim.openstreetmap.org")
OPEN_METEO_BASE_URL = _env("OPEN_METEO_BASE_URL", "https://api.open-meteo.com")
HTTP_TIMEOUT_SECONDS = float(_env("HTTP_TIMEOUT_SECONDS", "15") or "15")
OUTBOUND_USER_AGENT = _env(
    "OUTBOUND_USER_AGENT",
    "SpotterAI-RoutePlanner/1.0 (educational take-home; +https://github.com/)",
)
CACHE_TTL_ROUTE_SECONDS = _int("CACHE_TTL_ROUTE_SECONDS", 600)
CACHE_TTL_WEATHER_SECONDS = _int("CACHE_TTL_WEATHER_SECONDS", 1800)
CACHE_TTL_GEOCODE_SECONDS = _int("CACHE_TTL_GEOCODE_SECONDS", 86_400)

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "spotter-planner",
    }
}
