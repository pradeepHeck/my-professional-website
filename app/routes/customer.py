from datetime import date, timedelta
from decimal import Decimal

from flask import (
    Blueprint,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_login import current_user
from sqlalchemy import func

from app.decorators import customer_required
from app.extensions import db
from app.forms import (
    ChangePasswordForm,
    CustomerProfileForm,
    CustomerSupportForm,
    PickupBookingForm,
    ReviewForm,
)
from app.models import (
    MUMBAI_AREAS,
    ContactMessage,
    Notification,
    Payment,
    PickupRequest,
    PickupStatusHistory,
    Review,
    ScrapCategory,
    User,
)
from app.services import create_pickup_booking, populate_booking_category_choices

customer_bp = Blueprint("customer", __name__, url_prefix="/customer")


@customer_bp.route("/dashboard")
@customer_required
def dashboard():
    base_q = PickupRequest.query.filter_by(user_id=current_user.id)
    total_requests = base_q.count()
    pending_requests = base_q.filter(
        PickupRequest.status.in_(["Pending", "Confirmed", "Pickup Scheduled", "Pickup Assigned", "Picked Up", "Weight Verified", "Price Finalized"])
    ).count()
    completed_pickups = base_q.filter_by(status="Payment Completed").count()

    earnings_sum = (
        db.session.query(func.coalesce(func.sum(Payment.amount), 0))
        .filter(Payment.user_id == current_user.id, Payment.payment_status == "Paid")
        .scalar()
    )

    recent_bookings = (
        base_q.order_by(PickupRequest.created_at.desc()).limit(5).all()
    )
    notifications = (
        current_user.notifications.order_by(Notification.created_at.desc()).limit(5).all()
    )
    categories = (
        ScrapCategory.query.filter_by(is_active=True)
        .order_by(ScrapCategory.display_order.asc())
        .limit(6)
        .all()
    )

    return render_template(
        "customer/dashboard.html",
        total_requests=total_requests,
        pending_requests=pending_requests,
        completed_pickups=completed_pickups,
        total_earnings=Decimal(str(earnings_sum or 0)),
        recent_bookings=recent_bookings,
        notifications=notifications,
        categories=categories,
    )


@customer_bp.route("/profile", methods=["GET", "POST"])
@customer_required
def profile():
    profile_form = CustomerProfileForm(obj=current_user)
    password_form = ChangePasswordForm()

    if "save_profile" in request.form and profile_form.validate_on_submit():
        new_mobile = profile_form.mobile.data.strip()
        conflict = User.query.filter(User.mobile == new_mobile, User.id != current_user.id).first()
        if conflict:
            profile_form.mobile.errors.append("This mobile number is already registered with another account.")
        else:
            current_user.name = profile_form.name.data.strip()
            current_user.mobile = new_mobile
            current_user.area = (profile_form.area.data or "").strip() or None
            current_user.pincode = (profile_form.pincode.data or "").strip() or None
            current_user.address = (profile_form.address.data or "").strip() or None
            current_user.preferred_language = profile_form.preferred_language.data
            session["lang"] = current_user.preferred_language
            db.session.commit()
            flash("Your profile has been updated.", "success")
            return redirect(url_for("customer.profile"))

    if "change_password" in request.form and password_form.validate_on_submit():
        if not current_user.check_password(password_form.current_password.data):
            password_form.current_password.errors.append("Current password is incorrect.")
        else:
            current_user.set_password(password_form.new_password.data)
            db.session.commit()
            flash("Password updated successfully.", "success")
            return redirect(url_for("customer.profile"))

    return render_template(
        "customer/profile.html",
        profile_form=profile_form,
        password_form=password_form,
        mumbai_areas=MUMBAI_AREAS,
    )


@customer_bp.route("/sell-scrap", methods=["GET", "POST"])
@customer_required
def sell_scrap():
    form = PickupBookingForm()
    categories = populate_booking_category_choices(form)

    if request.method == "GET":
        form.customer_name.data = current_user.name
        form.email.data = current_user.email
        form.mobile.data = current_user.mobile
        if current_user.address:
            form.pickup_address.data = current_user.address
        if current_user.area:
            form.area.data = current_user.area
        if current_user.pincode:
            form.pincode.data = current_user.pincode
        preselect_cat = request.args.get("category_id", type=int)
        preselect_weight = request.args.get("weight", type=float)
        if preselect_cat:
            form.category_id.data = preselect_cat
        if preselect_weight and preselect_weight > 0:
            form.estimated_weight.data = Decimal(str(preselect_weight))
        form.preferred_date.data = date.today() + timedelta(days=1)

    if form.validate_on_submit():
        files = request.files.getlist("images")
        pickup_req, errors = create_pickup_booking(form, files, current_user)
        if errors:
            for err in errors:
                flash(err, "danger")
        else:
            flash(
                f"Scrap pickup booked! Booking ID: {pickup_req.booking_id}",
                "success",
            )
            return redirect(url_for("customer.track_pickup_detail", booking_id=pickup_req.booking_id))

    category_rates = {c.id: c.current_price for c in categories}
    return render_template(
        "customer/sell_scrap.html",
        form=form,
        categories=categories,
        category_rates=category_rates,
        mumbai_areas=MUMBAI_AREAS,
    )


@customer_bp.route("/requests")
@customer_required
def requests_list():
    status_filter = request.args.get("status", "").strip()
    search = request.args.get("q", "").strip()

    query = PickupRequest.query.filter_by(user_id=current_user.id)
    if status_filter:
        query = query.filter_by(status=status_filter)
    if search:
        like_term = f"%{search}%"
        query = query.join(ScrapCategory).filter(
            PickupRequest.booking_id.ilike(like_term)
            | PickupRequest.area.ilike(like_term)
            | ScrapCategory.name.ilike(like_term)
        )

    bookings = query.order_by(PickupRequest.created_at.desc()).all()
    return render_template(
        "customer/requests.html",
        bookings=bookings,
        status_filter=status_filter,
        search=search,
    )


@customer_bp.route("/requests/<booking_id>/cancel", methods=["POST"])
@customer_required
def cancel_request(booking_id: str):
    booking = PickupRequest.query.filter_by(
        booking_id=booking_id, user_id=current_user.id
    ).first_or_404()

    if booking.status not in {"Pending", "Confirmed", "Pickup Scheduled"}:
        flash(
            f"Booking {booking_id} cannot be cancelled because it is already '{booking.status}'.",
            "warning",
        )
        return redirect(url_for("customer.track_pickup_detail", booking_id=booking.booking_id))

    booking.status = "Cancelled"
    db.session.add(
        PickupStatusHistory(
            pickup_request_id=booking.id,
            status="Cancelled",
            remarks="Cancelled by customer from Customer Panel.",
            updated_by_type="customer",
        )
    )
    db.session.add(
        Notification(
            user_id=current_user.id,
            pickup_request_id=booking.id,
            title=f"Booking {booking.booking_id} Cancelled",
            message="Your pickup request was cancelled at your request.",
            notification_type="status",
        )
    )
    db.session.commit()
    flash(f"Booking {booking.booking_id} has been cancelled.", "info")
    return redirect(url_for("customer.track_pickup_detail", booking_id=booking.booking_id))


@customer_bp.route("/track")
@customer_required
def track_pickup():
    booking_id = request.args.get("booking_id", "").strip().upper()
    if booking_id:
        return redirect(url_for("customer.track_pickup_detail", booking_id=booking_id))

    bookings = (
        PickupRequest.query.filter_by(user_id=current_user.id)
        .order_by(PickupRequest.created_at.desc())
        .all()
    )
    latest_booking = bookings[0] if bookings else None
    return render_template(
        "customer/track_pickup.html",
        booking=latest_booking,
        bookings=bookings,
        review_form=ReviewForm(),
    )


@customer_bp.route("/track/<booking_id>", methods=["GET", "POST"])
@customer_required
def track_pickup_detail(booking_id: str):
    booking = PickupRequest.query.filter_by(
        booking_id=booking_id, user_id=current_user.id
    ).first_or_404()
    bookings = (
        PickupRequest.query.filter_by(user_id=current_user.id)
        .order_by(PickupRequest.created_at.desc())
        .all()
    )
    existing_review = Review.query.filter_by(
        user_id=current_user.id, pickup_request_id=booking.id
    ).first()

    review_form = ReviewForm()
    if request.method == "GET":
        review_form.pickup_request_id.data = str(booking.id)
        review_form.reviewer_name.data = current_user.name
        review_form.area.data = current_user.area or booking.area

    if review_form.validate_on_submit():
        if booking.status != "Payment Completed":
            flash("You can submit a review once payment for this pickup is completed.", "warning")
        elif existing_review:
            flash("You have already submitted a review for this booking.", "info")
        else:
            rev = Review(
                user_id=current_user.id,
                pickup_request_id=booking.id,
                reviewer_name=review_form.reviewer_name.data.strip(),
                area=(review_form.area.data or "").strip() or booking.area,
                rating=review_form.rating.data,
                comment=review_form.comment.data.strip(),
                is_approved=False,
            )
            db.session.add(rev)
            db.session.commit()
            flash("Thank you! Your review has been submitted for moderation.", "success")
            return redirect(url_for("customer.track_pickup_detail", booking_id=booking.booking_id))

    return render_template(
        "customer/track_pickup.html",
        booking=booking,
        bookings=bookings,
        review_form=review_form,
        existing_review=existing_review,
    )


@customer_bp.route("/estimates")
@customer_required
def estimates():
    categories = (
        ScrapCategory.query.filter_by(is_active=True)
        .order_by(ScrapCategory.display_order.asc(), ScrapCategory.name.asc())
        .all()
    )
    bookings = (
        PickupRequest.query.filter_by(user_id=current_user.id)
        .order_by(PickupRequest.created_at.desc())
        .all()
    )
    return render_template(
        "customer/estimates.html",
        categories=categories,
        bookings=bookings,
    )


@customer_bp.route("/history")
@customer_required
def history():
    bookings = (
        PickupRequest.query.filter(
            PickupRequest.user_id == current_user.id,
            PickupRequest.status.in_(["Payment Completed", "Cancelled"]),
        )
        .order_by(PickupRequest.updated_at.desc())
        .all()
    )
    total_weight = sum(
        float(b.verified_weight or b.estimated_weight)
        for b in bookings
        if b.status == "Payment Completed"
    )
    total_payout = sum(
        float(b.final_price or b.estimated_price)
        for b in bookings
        if b.status == "Payment Completed"
    )
    return render_template(
        "customer/history.html",
        bookings=bookings,
        total_weight=total_weight,
        total_payout=total_payout,
    )


@customer_bp.route("/notifications")
@customer_required
def notifications():
    all_notifications = (
        current_user.notifications.order_by(Notification.created_at.desc()).all()
    )
    return render_template("customer/notifications.html", notifications=all_notifications)


@customer_bp.route("/notifications/<int:notif_id>/read", methods=["POST"])
@customer_required
def mark_notification_read(notif_id: int):
    notif = Notification.query.filter_by(id=notif_id, user_id=current_user.id).first_or_404()
    notif.is_read = True
    db.session.commit()
    return redirect(url_for("customer.notifications"))


@customer_bp.route("/notifications/read-all", methods=["POST"])
@customer_required
def mark_all_notifications_read():
    Notification.query.filter_by(user_id=current_user.id, is_read=False).update({"is_read": True})
    db.session.commit()
    flash("All notifications marked as read.", "success")
    return redirect(url_for("customer.notifications"))


@customer_bp.route("/support", methods=["GET", "POST"])
@customer_required
def support():
    form = CustomerSupportForm()
    user_bookings = (
        PickupRequest.query.filter_by(user_id=current_user.id)
        .order_by(PickupRequest.created_at.desc())
        .all()
    )
    form.pickup_request_id.choices = [(0, "General / No specific booking")] + [
        (b.id, f"{b.booking_id} — {b.category.name} ({b.status})") for b in user_bookings
    ]

    if request.method == "GET":
        form.name.data = current_user.name
        form.email.data = current_user.email
        form.mobile.data = current_user.mobile

    if form.validate_on_submit():
        req_id = form.pickup_request_id.data if form.pickup_request_id.data else None
        if req_id:
            owned = PickupRequest.query.filter_by(id=req_id, user_id=current_user.id).first()
            req_id = owned.id if owned else None

        ticket = ContactMessage(
            user_id=current_user.id,
            pickup_request_id=req_id,
            name=form.name.data.strip(),
            email=form.email.data.strip().lower(),
            mobile=(form.mobile.data or "").strip() or None,
            category=form.category.data,
            subject=form.subject.data.strip(),
            message=form.message.data.strip(),
            status="Open",
        )
        db.session.add(ticket)
        db.session.commit()
        flash("Support request submitted! You can track replies below.", "success")
        return redirect(url_for("customer.support"))

    tickets = (
        ContactMessage.query.filter_by(user_id=current_user.id)
        .order_by(ContactMessage.created_at.desc())
        .all()
    )
    return render_template("customer/support.html", form=form, tickets=tickets)
