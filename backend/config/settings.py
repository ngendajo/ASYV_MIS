from pathlib import Path
import os
from dotenv import load_dotenv
BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / '.env')
SECRET_KEY = os.getenv('DJANGO_SECRET_KEY', 'dev-only-unsafe-secret-change-me')
DEBUG = os.getenv('DJANGO_DEBUG','false').lower() == 'true'
if not DEBUG and SECRET_KEY == 'dev-only-unsafe-secret-change-me':
    raise RuntimeError('Configure DJANGO_SECRET_KEY before production deployment')
ALLOWED_HOSTS = [x.strip() for x in os.getenv('DJANGO_ALLOWED_HOSTS','127.0.0.1,localhost').split(',') if x.strip()]
INSTALLED_APPS = [
    "human_resources",
    'django.contrib.admin','django.contrib.auth','django.contrib.contenttypes',
    'django.contrib.sessions','django.contrib.messages','django.contrib.staticfiles',
    'rest_framework','rest_framework.authtoken','corsheaders','users','registry',
    'alumni_catalog','academics','lfhs_reports','residential_care',

    'family_attendance',
    'program_performance',
    'health_catalog',]
MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'corsheaders.middleware.CorsMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]
ROOT_URLCONF='config.urls'
TEMPLATES=[{'BACKEND':'django.template.backends.django.DjangoTemplates', 'DIRS':[],
 'APP_DIRS':True, 'OPTIONS':{'context_processors':[
 'django.template.context_processors.debug', 'django.template.context_processors.request',
 'django.contrib.auth.context_processors.auth','django.contrib.messages.context_processors.messages']}}]
WSGI_APPLICATION='config.wsgi.application'
DATABASES={'default':{'ENGINE':'django.db.backends.postgresql',
    'NAME':os.getenv('DB_NAME','asyv_mis'),'USER':os.getenv('DB_USER','asyv_app'),
    'PASSWORD':os.getenv('DB_PASSWORD',''),'HOST':os.getenv('DB_HOST','127.0.0.1'),
    'PORT':os.getenv('DB_PORT','5432'),'CONN_MAX_AGE':60}}
AUTH_USER_MODEL='users.User'
AUTH_PASSWORD_VALIDATORS=[
 {'NAME':'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
 {'NAME':'django.contrib.auth.password_validation.MinimumLengthValidator','OPTIONS':{'min_length':10}},
 {'NAME':'django.contrib.auth.password_validation.CommonPasswordValidator'},
 {'NAME':'django.contrib.auth.password_validation.NumericPasswordValidator'},
]
REST_FRAMEWORK={
 'DEFAULT_AUTHENTICATION_CLASSES':['rest_framework.authentication.TokenAuthentication'],
 'DEFAULT_PERMISSION_CLASSES':['rest_framework.permissions.IsAuthenticated'],
 'DEFAULT_PAGINATION_CLASS':'rest_framework.pagination.PageNumberPagination',
 'PAGE_SIZE':10,
 'DEFAULT_THROTTLE_CLASSES':['rest_framework.throttling.AnonRateThrottle'],
 'DEFAULT_THROTTLE_RATES':{'anon':'15/min','login':'8/min'},
}
CORS_ALLOWED_ORIGINS=[x.strip() for x in os.getenv('CORS_ALLOWED_ORIGINS','http://localhost:5173').split(',') if x.strip()]
LANGUAGE_CODE='en-us';TIME_ZONE='Africa/Kigali';USE_I18N=True;USE_TZ=True
STATIC_URL='static/';STATIC_ROOT=BASE_DIR/'staticfiles'
DEFAULT_AUTO_FIELD='django.db.models.BigAutoField'
SECURE_CONTENT_TYPE_NOSNIFF=True
SESSION_COOKIE_HTTPONLY=True
CSRF_COOKIE_HTTPONLY=True
X_FRAME_OPTIONS='DENY'

MEDIA_URL='/media/'
MEDIA_ROOT=BASE_DIR/'media'
FILE_UPLOAD_MAX_MEMORY_SIZE=3*1024*1024
DATA_UPLOAD_MAX_MEMORY_SIZE=4*1024*1024
