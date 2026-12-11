import os
from datetime import timedelta

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
INSTANCE_DIR = os.path.join(BASE_DIR, "instance")
UPLOAD_FOLDER = os.path.join(BASE_DIR, "app", "static", "uploads", "pickups")


class Config:
    """Base configuration for ScrapKart."""

    SECRET_KEY = os.environ.get("SECRET_KEY") or "scrapkart-dev-secret-key-change-in-production"
    SQLALCHEMY_DATABASE_URI = (
        os.environ.get("DATABASE_URL")
        or f"sqlite:///{os.path.join(INSTANCE_DIR, 'scrapkart.db')}"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,
    }

    # Security & Session configuration
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "false").lower() == "true"
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SAMESITE = "Lax"
    PERMANENT_SESSION_LIFETIME = timedelta(hours=12)
    WTF_CSRF_TIME_LIMIT = 3600

    # File upload settings (5 MB per file, max 15 MB request payload)
    UPLOAD_FOLDER = UPLOAD_FOLDER
    MAX_CONTENT_LENGTH = 15 * 1024 * 1024
    MAX_IMAGE_FILE_SIZE = 5 * 1024 * 1024
    MAX_IMAGES_PER_BOOKING = 5
    ALLOWED_IMAGE_EXTENSIONS = {"jpg", "jpeg", "png", "webp"}

    # Password reset settings
    RESET_TOKEN_EXPIRY_MINUTES = 30
    SHOW_DEV_RESET_LINK = os.environ.get("SHOW_DEV_RESET_LINK", "true").lower() == "true"

    # Pagination
    ITEMS_PER_PAGE = 12


class DevelopmentConfig(Config):
    DEBUG = True


class TestingConfig(Config):
    TESTING = True
    WTF_CSRF_ENABLED = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SHOW_DEV_RESET_LINK = True


config_by_name = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "default": DevelopmentConfig,
}
