"""
WMS Project Settings
====================
Main configuration file for the Warehouse Management System.
"""
from pathlib import Path

# Base directory of the project
BASE_DIR = Path(__file__).resolve().parent.parent

# Secret key - change this in production!
SECRET_KEY = 'django-insecure-wms-dev-key-change-in-production'

DEBUG = True
ALLOWED_HOSTS = ['*']

# All apps used in this project
INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    # Our WMS modules
    'accounts',
    'materials',
    'inbound',
    'warehouse',
    'dispatch',
    'billing',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'wms.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],  # global templates folder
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

# Database - SQLite for development
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': BASE_DIR / 'db.sqlite3',
    }
}

# Use our custom User model (defined in accounts/models.py)
AUTH_USER_MODEL = 'accounts.User'

# Where to redirect after login/logout
LOGIN_URL          = '/accounts/login/'
LOGIN_REDIRECT_URL = '/dashboard/'
LOGOUT_REDIRECT_URL= '/accounts/login/'

# Timezone
LANGUAGE_CODE = 'en-us'
TIME_ZONE     = 'Asia/Riyadh'
USE_I18N      = True
USE_TZ        = True

# Static files (CSS, JS)
STATIC_URL       = '/static/'
STATICFILES_DIRS = [BASE_DIR / 'static']
STATIC_ROOT      = BASE_DIR / 'staticfiles'

# Uploaded files (documents, barcodes)
MEDIA_URL  = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# Email - prints to console in dev, swap for SMTP in production
EMAIL_BACKEND    = 'django.core.mail.backends.console.EmailBackend'
DEFAULT_FROM_EMAIL = 'WMS System <noreply@wms.com>'

# Business constants
VAT_PERCENTAGE    = 15.0   # 15% VAT
SPACE_SQM_PER_UNIT = 25   # Each space unit = 25 square meters
