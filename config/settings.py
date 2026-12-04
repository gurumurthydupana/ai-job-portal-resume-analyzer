"""
Django settings for AI Job Portal & Resume Analyzer.
"""

from os import environ
from pathlib import Path
from urllib.parse import urlsplit

from decouple import RepositoryEnv, config
from django.core.exceptions import ImproperlyConfigured
from django.http.request import split_domain_port

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = config('SECRET_KEY', default='django-insecure-change-this-in-production-xyz-123')

DEBUG = config('DEBUG', default=True, cast=bool)


def comma_separated(value):
    return [item.strip() for item in value.split(',') if item.strip()]


def is_https_origin(value):
    try:
        origin = urlsplit(value)
        return (
            origin.scheme == 'https'
            and bool(split_domain_port(origin.netloc)[0])
            and not any((origin.path, origin.query, origin.fragment))
        )
    except ValueError:
        return False


DJANGO_PRODUCTION = config('DJANGO_PRODUCTION', default=False, cast=bool)
render_hostname = environ.get('RENDER_EXTERNAL_HOSTNAME', '')
ALLOWED_HOSTS = config(
    'ALLOWED_HOSTS',
    default=render_hostname if DJANGO_PRODUCTION else '127.0.0.1,localhost',
    cast=comma_separated,
)
CSRF_TRUSTED_ORIGINS = config(
    'CSRF_TRUSTED_ORIGINS',
    default=environ.get('RENDER_EXTERNAL_URL', '') if DJANGO_PRODUCTION else '',
    cast=comma_separated,
)

if DJANGO_PRODUCTION:
    if DEBUG:
        raise ImproperlyConfigured('DEBUG must be disabled in production.')
    SECRET_KEY = environ.get('SECRET_KEY', '')
    if len(SECRET_KEY) < 50 or len(set(SECRET_KEY)) < 5 or SECRET_KEY.startswith('django-insecure-'):
        raise ImproperlyConfigured('Set a strong SECRET_KEY in the production environment.')
    if not ALLOWED_HOSTS or any(
        host.startswith('.') or split_domain_port(host.lower()) != (host.lower(), '')
        for host in ALLOWED_HOSTS
    ):
        raise ImproperlyConfigured('Configure exact production hostnames in ALLOWED_HOSTS.')
    if not all(map(is_https_origin, CSRF_TRUSTED_ORIGINS)):
        raise ImproperlyConfigured('Configure exact HTTPS origins in CSRF_TRUSTED_ORIGINS.')

    SESSION_COOKIE_SECURE = True
    SESSION_COOKIE_HTTPONLY = True
    CSRF_COOKIE_SECURE = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    X_FRAME_OPTIONS = 'DENY'
    SECURE_SSL_REDIRECT = config('SECURE_SSL_REDIRECT', default=True, cast=bool)
    SECURE_HSTS_SECONDS = config('SECURE_HSTS_SECONDS', default=0, cast=int)
    if config('TRUST_PROXY_HTTPS_HEADER', default=False, cast=bool):
        SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')

# Application definition
INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',

    # Third-party apps
    'rest_framework',
    'rest_framework_simplejwt',
    'django_filters',
    'crispy_forms',
    'crispy_bootstrap5',

    # Local apps
    'accounts',
    'jobs',
    'applications',
    'resume_analyzer',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'

# SQLite by default. Other Django database backends require their own driver.
DATABASES = {
    'default': {
        'ENGINE': config('DB_ENGINE', default='django.db.backends.sqlite3'),
        'NAME': config('DB_NAME', default=str(BASE_DIR / 'db.sqlite3')),
        'USER': config('DB_USER', default=''),
        'PASSWORD': config('DB_PASSWORD', default=''),
        'HOST': config('DB_HOST', default=''),
        'PORT': config('DB_PORT', default=''),
    }
}

# Custom User Model
AUTH_USER_MODEL = 'accounts.User'

# Password validation
AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'Asia/Kolkata'
USE_I18N = True
USE_TZ = True

# Static files
STATIC_URL = '/static/'
STATICFILES_DIRS = [BASE_DIR / 'static']
STATIC_ROOT = BASE_DIR / 'staticfiles'
STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {
        'BACKEND': (
            'django.contrib.staticfiles.storage.StaticFilesStorage' if DEBUG
            else 'whitenoise.storage.CompressedManifestStaticFilesStorage'
        ),
    },
}

# Media files (resumes, profile pictures)
MEDIA_URL = '/media/'
MEDIA_ROOT = (BASE_DIR / config('MEDIA_ROOT', default='media')).resolve()
APPLICATION_RESUME_ROOT = (BASE_DIR / config('APPLICATION_RESUME_ROOT', default='private_resumes')).resolve()
if APPLICATION_RESUME_ROOT.is_relative_to(MEDIA_ROOT) or MEDIA_ROOT.is_relative_to(APPLICATION_RESUME_ROOT):
    raise ImproperlyConfigured('Application resume storage and media must use separate directories.')

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# Crispy Forms
CRISPY_ALLOWED_TEMPLATE_PACKS = 'bootstrap5'
CRISPY_TEMPLATE_PACK = 'bootstrap5'

# Django REST Framework
REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': (
        'rest_framework_simplejwt.authentication.JWTAuthentication',
        'rest_framework.authentication.SessionAuthentication',
    ),
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.IsAuthenticatedOrReadOnly',
    ],
    'DEFAULT_PAGINATION_CLASS': 'rest_framework.pagination.PageNumberPagination',
    'PAGE_SIZE': 10,
}

# JWT Settings
from datetime import timedelta
SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(days=1),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=7),
}

# Email configuration
EMAIL_BACKEND = config('EMAIL_BACKEND', default='django.core.mail.backends.console.EmailBackend')
EMAIL_HOST = config('EMAIL_HOST', default='smtp.gmail.com')
EMAIL_PORT = config('EMAIL_PORT', default=587, cast=int)
EMAIL_USE_TLS = config('EMAIL_USE_TLS', default=True, cast=bool)
EMAIL_HOST_USER = config('EMAIL_HOST_USER', default='')
EMAIL_HOST_PASSWORD = config('EMAIL_HOST_PASSWORD', default='')
DEFAULT_FROM_EMAIL = config('DEFAULT_FROM_EMAIL', default='noreply@aijobportal.com')

# Production reads Gemini configuration from the process environment.
_gemini_source = 'environment' if DJANGO_PRODUCTION else environ.get('GEMINI_CONFIG_SOURCE', 'dotenv')
_gemini_values = {}
if _gemini_source == 'environment':
    _gemini_values = environ
elif _gemini_source == 'dotenv':
    try:
        _gemini_values = RepositoryEnv(BASE_DIR / '.env').data
    except (OSError, UnicodeError):
        pass  # A missing or unreadable key only disables AI insights.

GEMINI_API_KEY = _gemini_values.get('GEMINI_API_KEY', '').strip()
GEMINI_MODEL = _gemini_values.get('GEMINI_MODEL', '').strip() or 'gemini-3.5-flash-lite'
del _gemini_values

# Login/Logout redirects
LOGIN_URL = '/accounts/login/'
LOGIN_REDIRECT_URL = '/dashboard/'
LOGOUT_REDIRECT_URL = '/'
