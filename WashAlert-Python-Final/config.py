import os

class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY', 'washalert-secret-key-2026')
    MYSQL_HOST = 'localhost'
    MYSQL_USER = 'root'
    MYSQL_PASSWORD = 'jm801050'
    MYSQL_DB = 'washalert_db'
    MYSQL_CURSORCLASS = 'DictCursor'
    WTF_CSRF_ENABLED = True
