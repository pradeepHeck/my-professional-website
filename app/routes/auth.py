import hashlib
import secrets
from datetime import timedelta
from urllib.parse import urljoin, urlparse

from flask import (
    Blueprint,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_login import current_user, login_user, logout_user

from app.extensions import db
from app.forms import (
    AdminLoginForm,
    ForgotPasswordForm,
    LoginForm,
    RegisterForm,
    ResetPasswordForm,
)
from app.models import Admin, Notification, PickupRequest, User, utc_now

auth_bp = Blueprint("auth", __name__, url_prefix="/auth")


def is_safe_redirect_url(target: str | None) -> bool:
    if not target:
        return False
    ref_url = urlparse(request.host_url)
    test_url = urlparse(urljoin(request.host_url, target))
    return test_url.scheme in ("http", "https") and ref_url.netloc == test_url.netloc


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(
            url_for("admin.dashboard") if current_user.is_admin else url_for("customer.dashboard")
        )

    form = LoginForm()
    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        user = User.query.filter_by(email=email).first()
        if user and user.check_password(form.password.data):
            if not user.is_active:
                flash(
                    "Your customer account is currently deactivated. Please contact support.",
                    "danger",
                )
                return render_template("auth/login.html", form=form)

            login_user(user, remember=form.remember_me.data)
            session["lang"] = user.preferred_language or "en"
            flash(f"Welcome back, {user.name}!", "success")
            next_url = request.args.get("next")
            if is_safe_redirect_url(next_url):
                return redirect(next_url)
            return redirect(url_for("customer.dashboard"))

        flash("Invalid email address or password.", "danger")

    return render_template("auth/login.html", form=form)


@auth_bp.route("/admin-login", methods=["GET", "POST"])
def admin_login():
    if current_user.is_authenticated:
        if current_user.is_admin:
            return redirect(url_for("admin.dashboard"))
        flash("You are signed in as a customer. Log out first to switch to Admin.", "info")
        return redirect(url_for("customer.dashboard"))

    form = AdminLoginForm()
    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        admin = Admin.query.filter_by(email=email).first()
        if admin and admin.check_password(form.password.data):
            if not admin.is_active:
                flash("This administrator account is deactivated.", "danger")
                return render_template("auth/admin_login.html", form=form)

            admin.last_login_at = utc_now()
            db.session.commit()
            login_user(admin, remember=form.remember_me.data)
            flash(f"Signed in to ScrapKart Admin as {admin.name}.", "success")
            next_url = request.args.get("next")
            if is_safe_redirect_url(next_url):
                return redirect(next_url)
            return redirect(url_for("admin.dashboard"))

        flash("Invalid administrator credentials.", "danger")

    return render_template("auth/admin_login.html", form=form)


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(
            url_for("admin.dashboard") if current_user.is_admin else url_for("customer.dashboard")
        )

    form = RegisterForm()
    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        mobile = form.mobile.data.strip()

        if User.query.filter_by(email=email).first():
            form.email.errors.append("An account with this email address already exists.")
        elif User.query.filter_by(mobile=mobile).first():
            form.mobile.errors.append("This mobile number is already registered.")
        else:
            user = User(
                name=form.name.data.strip(),
                email=email,
                mobile=mobile,
                area=(form.area.data or "").strip() or None,
                pincode=(form.pincode.data or "").strip() or None,
                address=(form.address.data or "").strip() or None,
                is_active=True,
                preferred_language=session.get("lang", "en"),
            )
            user.set_password(form.password.data)
            db.session.add(user)
            db.session.flush()

            # Attach any prior guest bookings matching email or mobile
            guest_bookings = PickupRequest.query.filter(
                PickupRequest.user_id.is_(None),
                (PickupRequest.email == email) | (PickupRequest.mobile == mobile),
            ).all()
            for booking in guest_bookings:
                booking.user_id = user.id

            db.session.add(
                Notification(
                    user_id=user.id,
                    title="Welcome to ScrapKart Mumbai!",
                    message=(
                        "Your account is active. Use the Price Calculator or click Sell Scrap "
                        "to schedule a doorstep pickup."
                    ),
                    notification_type="info",
                )
            )
            db.session.commit()

            login_user(user)
            flash("Account created successfully! Welcome to ScrapKart.", "success")
            return redirect(url_for("customer.dashboard"))

    return render_template("auth/register.html", form=form)


@auth_bp.route("/logout", methods=["GET", "POST"])
def logout():
    was_admin = getattr(current_user, "is_admin", False)
    logout_user()
    flash("You have been signed out securely.", "info")
    if was_admin:
        return redirect(url_for("auth.admin_login"))
    return redirect(url_for("main.home"))


@auth_bp.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    form = ForgotPasswordForm()
    dev_reset_url = None

    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        user = User.query.filter_by(email=email).first()
        if user:
            raw_token = secrets.token_urlsafe(32)
            token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
            expiry_mins = current_app.config.get("RESET_TOKEN_EXPIRY_MINUTES", 30)
            user.reset_token_hash = token_hash
            user.reset_token_expires_at = utc_now() + timedelta(minutes=expiry_mins)
            db.session.commit()

            if current_app.config.get("SHOW_DEV_RESET_LINK", False):
                dev_reset_url = url_for("auth.reset_password", token=raw_token, _external=True)

        flash(
            "If an account exists for that email address, a password reset link has been generated.",
            "info",
        )

    return render_template(
        "auth/forgot_password.html",
        form=form,
        dev_reset_url=dev_reset_url,
    )


@auth_bp.route("/reset-password/<token>", methods=["GET", "POST"])
def reset_password(token: str):
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    user = User.query.filter_by(reset_token_hash=token_hash).first()

    if (
        not user
        or not user.reset_token_expires_at
        or user.reset_token_expires_at < utc_now()
    ):
        flash("This password reset link is invalid or has expired.", "danger")
        return redirect(url_for("auth.forgot_password"))

    form = ResetPasswordForm()
    if form.validate_on_submit():
        user.set_password(form.password.data)
        user.reset_token_hash = None
        user.reset_token_expires_at = None
        db.session.commit()
        flash("Your password has been updated. Please sign in with your new password.", "success")
        return redirect(url_for("auth.login"))

    return render_template("auth/reset_password.html", form=form, token=token)
