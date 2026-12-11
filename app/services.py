from decimal import Decimal

from app.extensions import db
from app.models import (
    Notification,
    Payment,
    PickupImage,
    PickupRequest,
    PickupStatusHistory,
    ScrapCategory,
    User,
    utc_now,
)
from app.utils import generate_booking_id, validate_and_save_pickup_images


def populate_booking_category_choices(form) -> list[ScrapCategory]:
    categories = (
        ScrapCategory.query.filter_by(is_active=True)
        .order_by(ScrapCategory.display_order.asc(), ScrapCategory.name.asc())
        .all()
    )
    form.category_id.choices = [
        (cat.id, f"{cat.name} (₹{cat.current_price:.2f}/{cat.unit})") for cat in categories
    ]
    return categories


def create_pickup_booking(form, uploaded_files, current_customer=None):
    """
    Validate category & uploaded images, create PickupRequest + images + history + notification.
    Returns (pickup_request, error_list).
    """
    category = db.session.get(ScrapCategory, form.category_id.data)
    if not category or not category.is_active:
        return None, ["Selected scrap category is unavailable."]

    booking_id = generate_booking_id()
    saved_images, image_errors = validate_and_save_pickup_images(uploaded_files, booking_id)
    if image_errors:
        return None, image_errors

    est_weight = Decimal(str(form.estimated_weight.data)).quantize(Decimal("0.01"))
    rate_snapshot = Decimal(str(category.current_price)).quantize(Decimal("0.01"))
    est_price = (est_weight * rate_snapshot).quantize(Decimal("0.01"))

    email_clean = form.email.data.strip().lower()
    mobile_clean = form.mobile.data.strip()

    linked_user_id = None
    if current_customer and getattr(current_customer, "is_authenticated", False) and not current_customer.is_admin:
        linked_user_id = current_customer.id
    else:
        matched_user = User.query.filter(
            (User.email == email_clean) | (User.mobile == mobile_clean)
        ).first()
        if matched_user:
            linked_user_id = matched_user.id

    pickup_req = PickupRequest(
        booking_id=booking_id,
        user_id=linked_user_id,
        category_id=category.id,
        customer_name=form.customer_name.data.strip(),
        mobile=mobile_clean,
        email=email_clean,
        pickup_address=form.pickup_address.data.strip(),
        area=form.area.data.strip(),
        pincode=form.pincode.data.strip(),
        estimated_weight=est_weight,
        rate_per_kg_snapshot=rate_snapshot,
        estimated_price=est_price,
        preferred_date=form.preferred_date.data,
        preferred_time_slot=form.preferred_time_slot.data,
        instructions=(form.instructions.data or "").strip() or None,
        status="Pending",
    )
    db.session.add(pickup_req)
    db.session.flush()

    for img_data in saved_images:
        db.session.add(
            PickupImage(
                pickup_request_id=pickup_req.id,
                file_path=img_data["file_path"],
                original_filename=img_data["original_filename"],
                file_size_bytes=img_data["file_size_bytes"],
            )
        )

    db.session.add(
        PickupStatusHistory(
            pickup_request_id=pickup_req.id,
            status="Pending",
            remarks=f"Pickup booked for {est_weight} kg of {category.name}.",
            updated_by_type="customer" if linked_user_id else "system",
        )
    )

    if linked_user_id:
        db.session.add(
            Notification(
                user_id=linked_user_id,
                pickup_request_id=pickup_req.id,
                title="Pickup Request Confirmed",
                message=(
                    f"Booking {booking_id} for {est_weight} kg of {category.name} "
                    f"(Est. ₹{est_price}) has been placed."
                ),
                notification_type="booking",
            )
        )

    db.session.commit()
    return pickup_req, []


def apply_admin_booking_update(pickup_req: PickupRequest, form, admin_id: int) -> None:
    """Update booking status, verified weight, final price, schedule, and notify customer."""
    previous_status = pickup_req.status
    new_status = form.status.data

    pickup_req.status = new_status
    if form.verified_weight.data is not None:
        pickup_req.verified_weight = Decimal(str(form.verified_weight.data)).quantize(Decimal("0.01"))
    if form.final_price.data is not None:
        pickup_req.final_price = Decimal(str(form.final_price.data)).quantize(Decimal("0.01"))
    elif pickup_req.verified_weight is not None and pickup_req.final_price is None:
        pickup_req.final_price = (
            pickup_req.verified_weight * pickup_req.rate_per_kg_snapshot
        ).quantize(Decimal("0.01"))

    if form.scheduled_date.data:
        pickup_req.scheduled_date = form.scheduled_date.data
    if form.scheduled_time_slot.data:
        pickup_req.scheduled_time_slot = form.scheduled_time_slot.data
    if form.assigned_collector_name.data is not None:
        pickup_req.assigned_collector_name = form.assigned_collector_name.data.strip() or None
    if form.assigned_collector_phone.data is not None:
        pickup_req.assigned_collector_phone = form.assigned_collector_phone.data.strip() or None

    remarks = (form.admin_notes.data or "").strip()
    if remarks:
        pickup_req.admin_notes = remarks

    # Sync Payment row automatically if marked Payment Completed and no Payment record exists
    if new_status == "Payment Completed":
        payable_amount = pickup_req.final_price if pickup_req.final_price is not None else pickup_req.estimated_price
        if pickup_req.payment is None:
            db.session.add(
                Payment(
                    pickup_request_id=pickup_req.id,
                    user_id=pickup_req.user_id,
                    amount=payable_amount,
                    payment_method="UPI",
                    payment_status="Paid",
                    notes=remarks or "Marked completed via pickup status workflow.",
                    paid_at=utc_now(),
                    recorded_by_admin_id=admin_id,
                )
            )
        else:
            pickup_req.payment.payment_status = "Paid"
            if pickup_req.payment.paid_at is None:
                pickup_req.payment.paid_at = utc_now()

    if new_status != previous_status or remarks:
        db.session.add(
            PickupStatusHistory(
                pickup_request_id=pickup_req.id,
                status=new_status,
                remarks=remarks or f"Status updated from {previous_status} to {new_status}.",
                updated_by_type="admin",
                updated_by_admin_id=admin_id,
            )
        )

    if pickup_req.user_id and new_status != previous_status:
        db.session.add(
            Notification(
                user_id=pickup_req.user_id,
                pickup_request_id=pickup_req.id,
                title=f"Booking {pickup_req.booking_id}: {new_status}",
                message=(
                    f"Your scrap pickup request {pickup_req.booking_id} is now '{new_status}'."
                    + (f" Note: {remarks}" if remarks else "")
                ),
                notification_type="payment" if new_status == "Payment Completed" else "status",
            )
        )

    db.session.commit()
