from functools import wraps

from flask import abort, flash, redirect, request, url_for
from flask_login import current_user


def customer_required(view_func):
    """Restrict access to authenticated active customers only."""

    @wraps(view_func)
    def wrapped(*args, **kwargs):
        if not current_user.is_authenticated:
            flash("Please log in to access your customer panel.", "warning")
            return redirect(url_for("auth.login", next=request.url))
        if getattr(current_user, "is_admin", False):
            flash("Administrators must use the Admin Panel.", "info")
            return redirect(url_for("admin.dashboard"))
        if not getattr(current_user, "is_active", True):
            flash("Your account is currently deactivated. Please contact support.", "danger")
            return redirect(url_for("auth.logout"))
        return view_func(*args, **kwargs)

    return wrapped


def admin_required(view_func):
    """Restrict access to authenticated active administrators only."""

    @wraps(view_func)
    def wrapped(*args, **kwargs):
        if not current_user.is_authenticated:
            flash("Please sign in with an administrator account.", "warning")
            return redirect(url_for("auth.admin_login", next=request.url))
        if not getattr(current_user, "is_admin", False):
            abort(403)
        if not getattr(current_user, "is_active", True):
            abort(403)
        return view_func(*args, **kwargs)

    return wrapped
