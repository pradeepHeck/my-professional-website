import os
from urllib.parse import quote

from flask import Flask, render_template, request
from werkzeug.exceptions import RequestEntityTooLarge

from app.extensions import csrf, db, login_manager
from app.i18n import SUPPORTED_LANGUAGES, get_current_language, translate
from app.models import Admin, User, WebsiteSettings
from app.seed import seed_initial_data
from app.utils import BOOKING_PIPELINE_STEPS, format_inr, get_status_badge_class
from config import config_by_name


@login_manager.user_loader
def load_user(user_id: str):
    """Load either a Customer (User) or Administrator (Admin) from prefixed Flask-Login ID."""
    if not user_id or ":" not in user_id:
        return None
    role_prefix, raw_id = user_id.split(":", 1)
    try:
        pk = int(raw_id)
    except ValueError:
        return None
    if role_prefix == "admin":
        return db.session.get(Admin, pk)
    if role_prefix == "user":
        return db.session.get(User, pk)
    return None


def create_app(config_name: str | None = None, seed_db: bool = True) -> Flask:
    app = Flask(__name__, instance_relative_config=True)
    selected_config = config_name or os.environ.get("FLASK_ENV", "default")
    app.config.from_object(config_by_name.get(selected_config, config_by_name["default"]))

    os.makedirs(app.instance_path, exist_ok=True)
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    # Initialize extensions
    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    login_manager.login_view = "auth.login"
    login_manager.login_message = "Please sign in to access this page."
    login_manager.login_message_category = "warning"
    login_manager.session_protection = "strong"

    # Register blueprints
    from app.routes.admin import admin_bp
    from app.routes.auth import auth_bp
    from app.routes.customer import customer_bp
    from app.routes.main import main_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(customer_bp)
    app.register_blueprint(admin_bp)

    # Security response headers
    @app.after_request
    def apply_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response

    # Template context globals
    @app.context_processor
    def inject_globals():
        settings = WebsiteSettings.get_settings()
        wa_num = "".join(ch for ch in (settings.whatsapp_number or "") if ch.isdigit())
        wa_msg = quote(settings.whatsapp_message or "Hello ScrapKart!")
        whatsapp_url = f"https://wa.me/{wa_num}?text={wa_msg}" if wa_num else "#"
        return {
            "site_settings": settings,
            "whatsapp_url": whatsapp_url,
            "_t": translate,
            "current_lang": get_current_language(),
            "supported_langs": SUPPORTED_LANGUAGES,
            "status_badge_class": get_status_badge_class,
            "format_inr": format_inr,
            "pipeline_steps": BOOKING_PIPELINE_STEPS,
        }

    # Error handlers
    @app.errorhandler(403)
    def forbidden(error):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(error):
        return render_template("errors/404.html"), 404

    @app.errorhandler(RequestEntityTooLarge)
    def payload_too_large(error):
        return (
            render_template(
                "errors/500.html",
                error_title="Upload Size Limit Exceeded",
                error_message="Uploaded images exceed the maximum allowed total size (15 MB). Please upload smaller images.",
            ),
            413,
        )

    @app.errorhandler(500)
    def internal_error(error):
        db.session.rollback()
        return render_template("errors/500.html"), 500

    # Create tables and seed initial data
    with app.app_context():
        db.create_all()
        if seed_db:
            seed_initial_data()

    return app
