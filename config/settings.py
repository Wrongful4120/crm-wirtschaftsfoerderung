"""Einstellungen für das CRM der Wirtschaftsförderung.

Alle umgebungsabhängigen Werte kommen aus Umgebungsvariablen (siehe .env.example).
Ohne DATABASE_URL wird eine lokale SQLite-Datei verwendet, praktisch zum Ausprobieren.
"""

from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env(
    DEBUG=(bool, True),
    ALLOWED_HOSTS=(list, ["localhost", "127.0.0.1"]),
)
environ.Env.read_env(BASE_DIR / ".env")

SECRET_KEY = env("SECRET_KEY", default="nur-fuer-die-lokale-entwicklung-bitte-aendern")
DEBUG = env("DEBUG")
ALLOWED_HOSTS = env("ALLOWED_HOSTS")
CSRF_TRUSTED_ORIGINS = env.list(
    "CSRF_TRUSTED_ORIGINS", default=["http://localhost:8000", "http://127.0.0.1:8000"]
)

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    "simple_history",
    "konfiguration",
    "adressen",
    "kontakte",
    "serienmails",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "simple_history.middleware.HistoryRequestMiddleware",
    "konfiguration.middleware.AnmeldungErforderlichMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "konfiguration.context_processors.benutzerrechte",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": env.db("DATABASE_URL", default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}"),
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
]

LANGUAGE_CODE = "de"
TIME_ZONE = "Europe/Berlin"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "adressen:unternehmen_liste"
LOGOUT_REDIRECT_URL = "login"

# Mails: Im Prototyp gehen alle Mails an das lokale Testpostfach (Mailpit),
# nichts wird wirklich verschickt.
EMAIL_HOST = env("EMAIL_HOST", default="localhost")
EMAIL_PORT = env.int("EMAIL_PORT", default=1025)
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="crm@wirtschaftsfoerderung.example")

# Adresse, unter der das CRM erreichbar ist (für Abmeldelinks in Serienmails)
CRM_BASIS_URL = env("CRM_BASIS_URL", default="http://localhost:8000")
# Weboberfläche des Testpostfachs, wird in der Oberfläche verlinkt
MAILPIT_URL = env("MAILPIT_URL", default="http://localhost:8025")
# Sicherheitsgurt für den Prototyp: Serienmails gehen nur an Adressen,
# die auf ".example" enden (eine Domain, die nie zugestellt wird).
SERIENMAIL_NUR_EXAMPLE = env.bool("SERIENMAIL_NUR_EXAMPLE", default=True)
