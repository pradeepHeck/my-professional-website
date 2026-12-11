from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal

from flask import (
    Blueprint,
    Response,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import current_user
from sqlalchemy import func

from app.decorators import admin_required
from app.extensions import db
from app.forms import (
    AdminProfileForm,
    AdminRequestUpdateForm,
    CategoryForm,
    ChangePasswordForm,
    MessageReplyForm,
    PaymentRecordForm,
    PriceUpdateForm,
    WebsiteSettingsForm,
)
from app.models import (
    PICKUP_STATUSES,
    PICKUP_TIME_SLOTS,
    Admin,
    ContactMessage,
    Notification,
    Payment,
    PickupRequest,
    PickupStatusHistory,
    Review,
    ScrapCategory,
    ScrapPrice,
    User,
    WebsiteSettings,
    utc_now,
)
from app.services import apply_admin_booking_update
from app.utils import build_csv_bytes, slugify

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


@admin_bp.route("/dashboard")
@admin_required
def dashboard():
    total_customers = User.query.count()
    total_requests = PickupRequest.query.count()
    pending_bookings = PickupRequest.query.filter(
        PickupRequest.status.in_(["Pending", "Confirmed", "Pickup Scheduled", "Pickup Assigned"])
    ).count()
    completed_pickups = PickupRequest.query.filter_by(status="Payment Completed").count()

    weight_rows = PickupRequest.query.filter(PickupRequest.status != "Cancelled").all()
    total_scrap_weight = sum(
        float(r.verified_weight if r.verified_weight is not None else r.estimated_weight)
        for r in weight_rows
    )

    total_payments_dec = (
        db.session.query(func.coalesce(func.sum(Payment.amount), 0))
        .filter(Payment.payment_status == "Paid")
        .scalar()
    )
    total_payments = float(total_payments_dec or 0)

    recent_requests = (
        PickupRequest.query.order_by(PickupRequest.created_at.desc()).limit(8).all()
    )
    open_messages_count = ContactMessage.query.filter(
        ContactMessage.status.in_(["Open", "In Progress"])
    ).count()
    pending_reviews_count = Review.query.filter_by(is_approved=False).count()

    # Chart 1: Category-wise pickup weight
    cat_totals = defaultdict(float)
    for req in weight_rows:
        wt = float(req.verified_weight if req.verified_weight is not None else req.estimated_weight)
        cat_totals[req.category.name] += wt
    sorted_cats = sorted(cat_totals.items(), key=lambda x: x[1], reverse=True)[:8]
    cat_labels = [c[0] for c in sorted_cats]
    cat_weights = [round(c[1], 2) for c in sorted_cats]

    # Chart 2: Last 7 days request counts & payouts
    today = date.today()
    daily_labels = []
    daily_counts = []
    daily_revenue = []
    all_reqs = PickupRequest.query.all()
    for offset in range(6, -1, -1):
        d = today - timedelta(days=offset)
        daily_labels.append(d.strftime("%d %b"))
        day_reqs = [r for r in all_reqs if r.created_at.date() == d]
        daily_counts.append(len(day_reqs))
        day_paid = sum(
            float(r.final_price or r.estimated_price)
            for r in day_reqs
            if r.status == "Payment Completed"
        )
        daily_revenue.append(round(day_paid, 2))

    # Chart 3: Status distribution
    status_counts = defaultdict(int)
    for r in all_reqs:
        status_counts[r.status] += 1

    return render_template(
        "admin/dashboard.html",
        total_customers=total_customers,
        total_requests=total_requests,
        pending_bookings=pending_bookings,
        completed_pickups=completed_pickups,
        total_scrap_weight=round(total_scrap_weight, 2),
        total_payments=total_payments,
        recent_requests=recent_requests,
        open_messages_count=open_messages_count,
        pending_reviews_count=pending_reviews_count,
        cat_labels=cat_labels,
        cat_weights=cat_weights,
        daily_labels=daily_labels,
        daily_counts=daily_counts,
        daily_revenue=daily_revenue,
        status_counts=dict(status_counts),
    )


# ---------------------------------------------------------
# CUSTOMER MANAGEMENT
# ---------------------------------------------------------
@admin_bp.route("/customers")
@admin_required
def customers():
    search = request.args.get("q", "").strip()
    status_filter = request.args.get("status", "").strip()

    query = User.query
    if search:
        like = f"%{search}%"
        query = query.filter(
            User.name.ilike(like)
            | User.email.ilike(like)
            | User.mobile.ilike(like)
            | User.area.ilike(like)
        )
    if status_filter == "active":
        query = query.filter_by(is_active=True)
    elif status_filter == "inactive":
        query = query.filter_by(is_active=False)

    customer_list = query.order_by(User.created_at.desc()).all()
    return render_template(
        "admin/customers.html",
        customers=customer_list,
        search=search,
        status_filter=status_filter,
    )


@admin_bp.route("/customers/<int:user_id>")
@admin_required
def customer_detail(user_id: int):
    customer = db.get_or_404(User, user_id)
    bookings = customer.pickup_requests.order_by(PickupRequest.created_at.desc()).all()
    total_paid = (
        db.session.query(func.coalesce(func.sum(Payment.amount), 0))
        .filter(Payment.user_id == customer.id, Payment.payment_status == "Paid")
        .scalar()
    )
    return render_template(
        "admin/customer_detail.html",
        customer=customer,
        bookings=bookings,
        total_paid=float(total_paid or 0),
    )


@admin_bp.route("/customers/<int:user_id>/toggle-status", methods=["POST"])
@admin_required
def toggle_customer_status(user_id: int):
    customer = db.get_or_404(User, user_id)
    customer.is_active = not customer.is_active
    db.session.commit()
    state_label = "activated" if customer.is_active else "deactivated"
    flash(f"Customer account for {customer.name} has been {state_label}.", "success")
    return redirect(request.referrer or url_for("admin.customers"))


# ---------------------------------------------------------
# BOOKING / PICKUP REQUEST MANAGEMENT
# ---------------------------------------------------------
@admin_bp.route("/requests")
@admin_required
def requests_list():
    search = request.args.get("q", "").strip()
    status_filter = request.args.get("status", "").strip()
    category_id = request.args.get("category_id", type=int)

    query = PickupRequest.query
    if status_filter:
        query = query.filter_by(status=status_filter)
    if category_id:
        query = query.filter_by(category_id=category_id)
    if search:
        like = f"%{search}%"
        query = query.filter(
            PickupRequest.booking_id.ilike(like)
            | PickupRequest.customer_name.ilike(like)
            | PickupRequest.mobile.ilike(like)
            | PickupRequest.area.ilike(like)
            | PickupRequest.pincode.ilike(like)
        )

    bookings = query.order_by(PickupRequest.created_at.desc()).all()
    categories = ScrapCategory.query.order_by(ScrapCategory.name.asc()).all()
    return render_template(
        "admin/requests.html",
        bookings=bookings,
        categories=categories,
        statuses=PICKUP_STATUSES,
        search=search,
        status_filter=status_filter,
        selected_category_id=category_id,
    )


@admin_bp.route("/requests/<int:req_id>", methods=["GET", "POST"])
@admin_required
def request_detail(req_id: int):
    booking = db.get_or_404(PickupRequest, req_id)
    form = AdminRequestUpdateForm(obj=booking)
    if request.method == "GET":
        form.admin_notes.data = booking.admin_notes or ""
        if booking.scheduled_date:
            form.scheduled_date.data = booking.scheduled_date
        if booking.scheduled_time_slot:
            form.scheduled_time_slot.data = booking.scheduled_time_slot

    if form.validate_on_submit():
        apply_admin_booking_update(booking, form, current_user.id)
        flash(f"Booking {booking.booking_id} updated successfully.", "success")
        return redirect(url_for("admin.request_detail", req_id=booking.id))

    return render_template(
        "admin/request_detail.html",
        booking=booking,
        form=form,
        statuses=PICKUP_STATUSES,
    )


@admin_bp.route("/requests/<int:req_id>/quick-action", methods=["POST"])
@admin_required
def request_quick_action(req_id: int):
    booking = db.get_or_404(PickupRequest, req_id)
    action = request.form.get("action", "")
    if action == "confirm" and booking.status == "Pending":
        booking.status = "Confirmed"
        remark = "Request confirmed by administrator."
    elif action == "reject" and booking.status not in {"Payment Completed", "Cancelled"}:
        booking.status = "Cancelled"
        remark = request.form.get("reason", "").strip() or "Request cancelled/rejected by administrator."
    else:
        flash("Action not applicable for current booking status.", "warning")
        return redirect(url_for("admin.request_detail", req_id=booking.id))

    db.session.add(
        PickupStatusHistory(
            pickup_request_id=booking.id,
            status=booking.status,
            remarks=remark,
            updated_by_type="admin",
            updated_by_admin_id=current_user.id,
        )
    )
    if booking.user_id:
        db.session.add(
            Notification(
                user_id=booking.user_id,
                pickup_request_id=booking.id,
                title=f"Booking {booking.booking_id}: {booking.status}",
                message=remark,
                notification_type="status",
            )
        )
    db.session.commit()
    flash(f"Booking {booking.booking_id} updated to {booking.status}.", "success")
    return redirect(request.referrer or url_for("admin.request_detail", req_id=booking.id))


# ---------------------------------------------------------
# SCRAP CATEGORY MANAGEMENT
# ---------------------------------------------------------
@admin_bp.route("/categories", methods=["GET", "POST"])
@admin_required
def categories():
    form = CategoryForm()
    edit_id = request.args.get("edit_id", type=int) or request.form.get("category_id", type=int)
    edit_category = db.session.get(ScrapCategory, edit_id) if edit_id else None

    if request.method == "GET" and edit_category:
        form.name.data = edit_category.name
        form.name_hi.data = edit_category.name_hi
        form.description.data = edit_category.description
        form.icon_class.data = edit_category.icon_class
        form.display_order.data = edit_category.display_order
        form.is_active.data = edit_category.is_active
        if edit_category.active_price_record:
            form.initial_price.data = edit_category.active_price_record.price_per_kg
            form.min_weight_kg.data = edit_category.active_price_record.min_weight_kg

    if form.validate_on_submit():
        target_id = request.form.get("category_id", type=int)
        if target_id:
            cat = db.get_or_404(ScrapCategory, target_id)
            cat.name = form.name.data.strip()
            cat.name_hi = (form.name_hi.data or "").strip() or None
            cat.description = form.description.data.strip()
            cat.icon_class = form.icon_class.data.strip() or "bi-recycle"
            cat.display_order = form.display_order.data or 1
            cat.is_active = bool(form.is_active.data)
            if form.initial_price.data is not None:
                for p in cat.prices:
                    p.is_active = False
                db.session.add(
                    ScrapPrice(
                        category_id=cat.id,
                        price_per_kg=Decimal(str(form.initial_price.data)),
                        min_weight_kg=Decimal(str(form.min_weight_kg.data or 1)),
                        notes="Updated via Category Management",
                        is_active=True,
                        effective_date=date.today(),
                        updated_by_admin_id=current_user.id,
                    )
                )
            db.session.commit()
            flash(f"Category '{cat.name}' updated.", "success")
            return redirect(url_for("admin.categories"))
        else:
            name_clean = form.name.data.strip()
            slug = slugify(name_clean)
            if ScrapCategory.query.filter(
                (ScrapCategory.name == name_clean) | (ScrapCategory.slug == slug)
            ).first():
                flash("A category with that name already exists.", "danger")
            else:
                cat = ScrapCategory(
                    name=name_clean,
                    name_hi=(form.name_hi.data or "").strip() or None,
                    slug=slug,
                    description=form.description.data.strip(),
                    image_path="images/categories/default.svg",
                    icon_class=form.icon_class.data.strip() or "bi-recycle",
                    display_order=form.display_order.data or 99,
                    is_active=bool(form.is_active.data),
                )
                db.session.add(cat)
                db.session.flush()
                rate = Decimal(str(form.initial_price.data or 10.00))
                min_wt = Decimal(str(form.min_weight_kg.data or 1.00))
                db.session.add(
                    ScrapPrice(
                        category_id=cat.id,
                        price_per_kg=rate,
                        min_weight_kg=min_wt,
                        notes="Initial category rate",
                        is_active=True,
                        effective_date=date.today(),
                        updated_by_admin_id=current_user.id,
                    )
                )
                db.session.commit()
                flash(f"Category '{cat.name}' added with rate ₹{rate}/kg.", "success")
                return redirect(url_for("admin.categories"))

    all_categories = (
        ScrapCategory.query.order_by(ScrapCategory.display_order.asc(), ScrapCategory.name.asc()).all()
    )
    return render_template(
        "admin/categories.html",
        categories=all_categories,
        form=form,
        edit_category=edit_category,
    )


@admin_bp.route("/categories/<int:cat_id>/toggle", methods=["POST"])
@admin_required
def toggle_category(cat_id: int):
    cat = db.get_or_404(ScrapCategory, cat_id)
    cat.is_active = not cat.is_active
    db.session.commit()
    flash(
        f"Category '{cat.name}' is now {'active' if cat.is_active else 'inactive'}.",
        "success",
    )
    return redirect(url_for("admin.categories"))


@admin_bp.route("/categories/<int:cat_id>/delete", methods=["POST"])
@admin_required
def delete_category(cat_id: int):
    cat = db.get_or_404(ScrapCategory, cat_id)
    if cat.pickup_requests.count() > 0:
        cat.is_active = False
        db.session.commit()
        flash(
            f"Category '{cat.name}' has existing bookings so it was deactivated instead of deleted.",
            "warning",
        )
    else:
        db.session.delete(cat)
        db.session.commit()
        flash(f"Category '{cat.name}' deleted.", "success")
    return redirect(url_for("admin.categories"))


# ---------------------------------------------------------
# SCRAP PRICE MANAGEMENT
# ---------------------------------------------------------
@admin_bp.route("/prices", methods=["GET", "POST"])
@admin_required
def prices():
    categories = (
        ScrapCategory.query.order_by(ScrapCategory.display_order.asc(), ScrapCategory.name.asc()).all()
    )
    form = PriceUpdateForm()
    form.category_id.choices = [(c.id, c.name) for c in categories]

    if form.validate_on_submit():
        cat = db.get_or_404(ScrapCategory, form.category_id.data)
        for existing in cat.prices:
            existing.is_active = False
        new_price = ScrapPrice(
            category_id=cat.id,
            price_per_kg=Decimal(str(form.price_per_kg.data)).quantize(Decimal("0.01")),
            min_weight_kg=Decimal(str(form.min_weight_kg.data)).quantize(Decimal("0.01")),
            notes=(form.notes.data or "").strip() or "Updated by Admin",
            is_active=True,
            effective_date=date.today(),
            updated_by_admin_id=current_user.id,
        )
        db.session.add(new_price)
        db.session.commit()
        flash(
            f"Updated rate for {cat.name} to ₹{new_price.price_per_kg}/kg.",
            "success",
        )
        return redirect(url_for("admin.prices"))

    price_history = ScrapPrice.query.order_by(ScrapPrice.created_at.desc()).limit(25).all()
    return render_template(
        "admin/prices.html",
        categories=categories,
        form=form,
        price_history=price_history,
    )


# ---------------------------------------------------------
# PICKUP SCHEDULING MANAGEMENT
# ---------------------------------------------------------
@admin_bp.route("/scheduling", methods=["GET", "POST"])
@admin_required
def scheduling():
    if request.method == "POST":
        req_id = request.form.get("request_id", type=int)
        booking = db.get_or_404(PickupRequest, req_id)
        sched_date_raw = request.form.get("scheduled_date", "").strip()
        sched_slot = request.form.get("scheduled_time_slot", "").strip()
        collector_name = request.form.get("assigned_collector_name", "").strip()
        collector_phone = request.form.get("assigned_collector_phone", "").strip()

        if sched_date_raw:
            try:
                booking.scheduled_date = datetime.strptime(sched_date_raw, "%Y-%m-%d").date()
            except ValueError:
                flash("Invalid scheduled date format.", "danger")
                return redirect(url_for("admin.scheduling"))
        if sched_slot:
            booking.scheduled_time_slot = sched_slot
        booking.assigned_collector_name = collector_name or None
        booking.assigned_collector_phone = collector_phone or None

        if booking.status in {"Pending", "Confirmed"}:
            booking.status = "Pickup Assigned" if collector_name else "Pickup Scheduled"
            db.session.add(
                PickupStatusHistory(
                    pickup_request_id=booking.id,
                    status=booking.status,
                    remarks=(
                        f"Scheduled for {booking.effective_pickup_date} ({booking.effective_time_slot}). "
                        + (f"Collector: {collector_name}" if collector_name else "")
                    ),
                    updated_by_type="admin",
                    updated_by_admin_id=current_user.id,
                )
            )
            if booking.user_id:
                db.session.add(
                    Notification(
                        user_id=booking.user_id,
                        pickup_request_id=booking.id,
                        title=f"Pickup Scheduled: {booking.booking_id}",
                        message=(
                            f"Your pickup is scheduled for {booking.effective_pickup_date} "
                            f"({booking.effective_time_slot})."
                        ),
                        notification_type="status",
                    )
                )
        db.session.commit()
        flash(f"Schedule updated for {booking.booking_id}.", "success")
        return redirect(url_for("admin.scheduling"))

    filter_date = request.args.get("date", "").strip()
    slot_filter = request.args.get("slot", "").strip()

    query = PickupRequest.query.filter(
        PickupRequest.status.notin_(["Payment Completed", "Cancelled"])
    )
    if filter_date:
        try:
            parsed_d = datetime.strptime(filter_date, "%Y-%m-%d").date()
            query = query.filter(
                (PickupRequest.scheduled_date == parsed_d)
                | ((PickupRequest.scheduled_date.is_(None)) & (PickupRequest.preferred_date == parsed_d))
            )
        except ValueError:
            pass
    if slot_filter:
        query = query.filter(
            (PickupRequest.scheduled_time_slot == slot_filter)
            | ((PickupRequest.scheduled_time_slot.is_(None)) & (PickupRequest.preferred_time_slot == slot_filter))
        )

    upcoming_bookings = query.order_by(PickupRequest.preferred_date.asc()).all()
    return render_template(
        "admin/scheduling.html",
        bookings=upcoming_bookings,
        time_slots=PICKUP_TIME_SLOTS,
        filter_date=filter_date,
        slot_filter=slot_filter,
    )


# ---------------------------------------------------------
# PAYMENT MANAGEMENT
# ---------------------------------------------------------
@admin_bp.route("/payments", methods=["GET", "POST"])
@admin_required
def payments():
    form = PaymentRecordForm()
    eligible_bookings = (
        PickupRequest.query.filter(PickupRequest.status != "Cancelled")
        .order_by(PickupRequest.created_at.desc())
        .all()
    )
    form.pickup_request_id.choices = [
        (
            b.id,
            f"{b.booking_id} — {b.customer_name} ({b.category.name}, ₹{b.final_price or b.estimated_price})",
        )
        for b in eligible_bookings
    ]

    if form.validate_on_submit():
        booking = db.get_or_404(PickupRequest, form.pickup_request_id.data)
        amount = Decimal(str(form.amount.data)).quantize(Decimal("0.01"))
        payment = booking.payment
        if payment is None:
            payment = Payment(
                pickup_request_id=booking.id,
                user_id=booking.user_id,
                amount=amount,
                payment_method=form.payment_method.data,
                payment_status=form.payment_status.data,
                transaction_reference=(form.transaction_reference.data or "").strip() or None,
                notes=(form.notes.data or "").strip() or None,
                paid_at=utc_now() if form.payment_status.data == "Paid" else None,
                recorded_by_admin_id=current_user.id,
            )
            db.session.add(payment)
        else:
            payment.amount = amount
            payment.payment_method = form.payment_method.data
            payment.payment_status = form.payment_status.data
            payment.transaction_reference = (form.transaction_reference.data or "").strip() or None
            payment.notes = (form.notes.data or "").strip() or None
            payment.recorded_by_admin_id = current_user.id
            if form.payment_status.data == "Paid" and payment.paid_at is None:
                payment.paid_at = utc_now()

        if booking.final_price is None:
            booking.final_price = amount

        if form.payment_status.data == "Paid" and booking.status != "Payment Completed":
            booking.status = "Payment Completed"
            db.session.add(
                PickupStatusHistory(
                    pickup_request_id=booking.id,
                    status="Payment Completed",
                    remarks=(
                        f"Payment of ₹{amount} completed via {payment.payment_method}."
                        + (f" Ref: {payment.transaction_reference}" if payment.transaction_reference else "")
                    ),
                    updated_by_type="admin",
                    updated_by_admin_id=current_user.id,
                )
            )
            if booking.user_id:
                db.session.add(
                    Notification(
                        user_id=booking.user_id,
                        pickup_request_id=booking.id,
                        title=f"Payment Completed ({booking.booking_id})",
                        message=f"₹{amount} paid via {payment.payment_method}. Thank you for recycling with ScrapKart!",
                        notification_type="payment",
                    )
                )

        db.session.commit()
        flash(f"Payment record saved for {booking.booking_id}.", "success")
        return redirect(url_for("admin.payments"))

    status_filter = request.args.get("status", "").strip()
    pay_q = Payment.query
    if status_filter:
        pay_q = pay_q.filter_by(payment_status=status_filter)
    payment_list = pay_q.order_by(Payment.created_at.desc()).all()

    total_paid = sum(float(p.amount) for p in Payment.query.filter_by(payment_status="Paid").all())
    total_pending = sum(float(p.amount) for p in Payment.query.filter_by(payment_status="Pending").all())

    return render_template(
        "admin/payments.html",
        form=form,
        payments=payment_list,
        status_filter=status_filter,
        total_paid=total_paid,
        total_pending=total_pending,
    )


# ---------------------------------------------------------
# REVIEWS MANAGEMENT
# ---------------------------------------------------------
@admin_bp.route("/reviews")
@admin_required
def reviews():
    all_reviews = Review.query.order_by(Review.created_at.desc()).all()
    return render_template("admin/reviews.html", reviews=all_reviews)


@admin_bp.route("/reviews/<int:review_id>/toggle", methods=["POST"])
@admin_required
def toggle_review(review_id: int):
    rev = db.get_or_404(Review, review_id)
    rev.is_approved = not rev.is_approved
    db.session.commit()
    flash(
        f"Review by {rev.reviewer_name} {'approved' if rev.is_approved else 'hidden'}.",
        "success",
    )
    return redirect(url_for("admin.reviews"))


@admin_bp.route("/reviews/<int:review_id>/delete", methods=["POST"])
@admin_required
def delete_review(review_id: int):
    rev = db.get_or_404(Review, review_id)
    db.session.delete(rev)
    db.session.commit()
    flash("Review deleted.", "info")
    return redirect(url_for("admin.reviews"))


# ---------------------------------------------------------
# CONTACT & SUPPORT MESSAGES
# ---------------------------------------------------------
@admin_bp.route("/messages", methods=["GET", "POST"])
@admin_required
def messages():
    if request.method == "POST":
        msg_id = request.form.get("message_id", type=int)
        msg = db.get_or_404(ContactMessage, msg_id)
        form = MessageReplyForm()
        if form.validate_on_submit():
            msg.status = form.status.data
            msg.admin_reply = form.admin_reply.data.strip()
            msg.replied_at = utc_now()
            if msg.user_id:
                db.session.add(
                    Notification(
                        user_id=msg.user_id,
                        pickup_request_id=msg.pickup_request_id,
                        title=f"Support Reply: {msg.subject[:50]}",
                        message=f"Admin replied ({msg.status}): {msg.admin_reply}",
                        notification_type="support",
                    )
                )
            db.session.commit()
            flash("Reply sent and ticket status updated.", "success")
            return redirect(url_for("admin.messages"))
        flash("Please enter a valid reply.", "danger")

    status_filter = request.args.get("status", "").strip()
    query = ContactMessage.query
    if status_filter:
        query = query.filter_by(status=status_filter)
    all_messages = query.order_by(ContactMessage.created_at.desc()).all()
    reply_form = MessageReplyForm()
    return render_template(
        "admin/messages.html",
        messages=all_messages,
        status_filter=status_filter,
        reply_form=reply_form,
    )


# ---------------------------------------------------------
# REPORTS & ANALYTICS + CSV EXPORTS
# ---------------------------------------------------------
def _compute_reports_data():
    all_reqs = PickupRequest.query.order_by(PickupRequest.created_at.desc()).all()
    today = date.today()

    # Daily report (last 14 days)
    daily_map = {}
    for offset in range(13, -1, -1):
        d = today - timedelta(days=offset)
        daily_map[d] = {"label": d.strftime("%Y-%m-%d"), "bookings": 0, "completed": 0, "weight": 0.0, "payout": 0.0}

    # Weekly report (last 8 weeks)
    weekly_map = {}
    for w in range(7, -1, -1):
        week_start = today - timedelta(days=today.weekday() + (w * 7))
        weekly_map[week_start] = {
            "label": f"{week_start.strftime('%d %b')} - {(week_start + timedelta(days=6)).strftime('%d %b %Y')}",
            "bookings": 0,
            "completed": 0,
            "weight": 0.0,
            "payout": 0.0,
        }

    # Monthly report (last 6 months)
    monthly_map = {}
    for m_off in range(5, -1, -1):
        year = today.year
        month = today.month - m_off
        while month <= 0:
            month += 12
            year -= 1
        key = f"{year:04d}-{month:02d}"
        monthly_map[key] = {
            "label": datetime(year, month, 1).strftime("%b %Y"),
            "bookings": 0,
            "completed": 0,
            "weight": 0.0,
            "payout": 0.0,
        }

    # Category-wise report
    cat_map = defaultdict(lambda: {"name": "", "bookings": 0, "completed": 0, "weight": 0.0, "payout": 0.0})

    for req in all_reqs:
        req_date = req.created_at.date()
        wt = float(req.verified_weight if req.verified_weight is not None else req.estimated_weight)
        is_completed = req.status == "Payment Completed"
        payout = float(req.final_price or req.estimated_price) if is_completed else 0.0
        is_active_booking = req.status != "Cancelled"

        if req_date in daily_map:
            daily_map[req_date]["bookings"] += 1
            if is_completed:
                daily_map[req_date]["completed"] += 1
                daily_map[req_date]["payout"] += payout
            if is_active_booking:
                daily_map[req_date]["weight"] += wt

        req_week_start = req_date - timedelta(days=req_date.weekday())
        if req_week_start in weekly_map:
            weekly_map[req_week_start]["bookings"] += 1
            if is_completed:
                weekly_map[req_week_start]["completed"] += 1
                weekly_map[req_week_start]["payout"] += payout
            if is_active_booking:
                weekly_map[req_week_start]["weight"] += wt

        m_key = req_date.strftime("%Y-%m")
        if m_key in monthly_map:
            monthly_map[m_key]["bookings"] += 1
            if is_completed:
                monthly_map[m_key]["completed"] += 1
                monthly_map[m_key]["payout"] += payout
            if is_active_booking:
                monthly_map[m_key]["weight"] += wt

        c_name = req.category.name
        cat_map[c_name]["name"] = c_name
        cat_map[c_name]["bookings"] += 1
        if is_completed:
            cat_map[c_name]["completed"] += 1
            cat_map[c_name]["payout"] += payout
        if is_active_booking:
            cat_map[c_name]["weight"] += wt

    # Customer activity report
    customer_rows = []
    for u in User.query.order_by(User.created_at.desc()).all():
        u_reqs = u.pickup_requests.all()
        u_completed = [r for r in u_reqs if r.status == "Payment Completed"]
        u_weight = sum(float(r.verified_weight or r.estimated_weight) for r in u_reqs if r.status != "Cancelled")
        u_payout = sum(float(r.final_price or r.estimated_price) for r in u_completed)
        customer_rows.append(
            {
                "id": u.id,
                "name": u.name,
                "email": u.email,
                "mobile": u.mobile,
                "area": u.area or "—",
                "total_bookings": len(u_reqs),
                "completed_pickups": len(u_completed),
                "total_weight": round(u_weight, 2),
                "total_payout": round(u_payout, 2),
                "status": "Active" if u.is_active else "Inactive",
            }
        )

    return {
        "daily": list(daily_map.values()),
        "weekly": list(weekly_map.values()),
        "monthly": list(monthly_map.values()),
        "category": sorted(cat_map.values(), key=lambda x: x["weight"], reverse=True),
        "customers": customer_rows,
    }


@admin_bp.route("/reports")
@admin_required
def reports():
    report_data = _compute_reports_data()
    return render_template("admin/reports.html", report_data=report_data)


@admin_bp.route("/reports/export/<report_type>")
@admin_required
def export_report_csv(report_type: str):
    report_data = _compute_reports_data()

    if report_type in {"daily", "weekly", "monthly"}:
        headers = ["Period", "Total Bookings", "Completed Pickups", "Scrap Weight (kg)", "Total Payout (INR)"]
        rows = [
            [
                item["label"],
                item["bookings"],
                item["completed"],
                f"{item['weight']:.2f}",
                f"{item['payout']:.2f}",
            ]
            for item in report_data[report_type]
        ]
    elif report_type == "category":
        headers = ["Scrap Category", "Total Bookings", "Completed Pickups", "Scrap Weight (kg)", "Total Payout (INR)"]
        rows = [
            [
                item["name"],
                item["bookings"],
                item["completed"],
                f"{item['weight']:.2f}",
                f"{item['payout']:.2f}",
            ]
            for item in report_data["category"]
        ]
    elif report_type == "customers":
        headers = [
            "Customer ID",
            "Name",
            "Email",
            "Mobile",
            "Mumbai Area",
            "Total Bookings",
            "Completed Pickups",
            "Total Weight (kg)",
            "Total Earnings (INR)",
            "Account Status",
        ]
        rows = [
            [
                c["id"],
                c["name"],
                c["email"],
                c["mobile"],
                c["area"],
                c["total_bookings"],
                c["completed_pickups"],
                f"{c['total_weight']:.2f}",
                f"{c['total_payout']:.2f}",
                c["status"],
            ]
            for c in report_data["customers"]
        ]
    else:
        flash("Unknown report export type.", "danger")
        return redirect(url_for("admin.reports"))

    csv_bytes = build_csv_bytes(headers, rows)
    filename = f"scrapkart_{report_type}_report_{date.today().isoformat()}.csv"
    return Response(
        csv_bytes,
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


# ---------------------------------------------------------
# ADMIN PROFILE & WEBSITE SETTINGS
# ---------------------------------------------------------
@admin_bp.route("/profile", methods=["GET", "POST"])
@admin_required
def profile():
    profile_form = AdminProfileForm(obj=current_user)
    password_form = ChangePasswordForm()

    if "save_admin_profile" in request.form and profile_form.validate_on_submit():
        new_email = profile_form.email.data.strip().lower()
        conflict = Admin.query.filter(Admin.email == new_email, Admin.id != current_user.id).first()
        if conflict:
            profile_form.email.errors.append("Another admin already uses this email.")
        else:
            current_user.name = profile_form.name.data.strip()
            current_user.email = new_email
            current_user.mobile = (profile_form.mobile.data or "").strip() or None
            db.session.commit()
            flash("Admin profile updated.", "success")
            return redirect(url_for("admin.profile"))

    if "change_admin_password" in request.form and password_form.validate_on_submit():
        if not current_user.check_password(password_form.current_password.data):
            password_form.current_password.errors.append("Current password is incorrect.")
        else:
            current_user.set_password(password_form.new_password.data)
            db.session.commit()
            flash("Admin password changed successfully.", "success")
            return redirect(url_for("admin.profile"))

    return render_template(
        "admin/profile.html",
        profile_form=profile_form,
        password_form=password_form,
    )


@admin_bp.route("/settings", methods=["GET", "POST"])
@admin_required
def settings():
    site_settings = WebsiteSettings.get_settings()
    form = WebsiteSettingsForm(obj=site_settings)

    if form.validate_on_submit():
        form.populate_obj(site_settings)
        site_settings.whatsapp_number = "".join(
            ch for ch in (form.whatsapp_number.data or "") if ch.isdigit()
        )
        db.session.commit()
        flash("Website settings saved successfully.", "success")
        return redirect(url_for("admin.settings"))

    return render_template("admin/settings.html", form=form)
