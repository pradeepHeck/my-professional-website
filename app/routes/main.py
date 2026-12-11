from datetime import date, timedelta
from decimal import Decimal

from flask import (
    Blueprint,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_login import current_user

from app.extensions import db
from app.forms import ContactForm, PickupBookingForm
from app.i18n import SUPPORTED_LANGUAGES
from app.models import (
    MUMBAI_AREAS,
    ContactMessage,
    PickupRequest,
    Review,
    ScrapCategory,
)
from app.services import create_pickup_booking, populate_booking_category_choices

main_bp = Blueprint("main", __name__)


FAQ_ITEMS = [
    {
        "q": "Which areas in Mumbai does ScrapKart serve?",
        "a": "ScrapKart operates across Mumbai, including Andheri, Bandra, Dadar, Powai, Goregaon, Malad, Borivali, Chembur, Ghatkopar, Lower Parel, Worli, Colaba, and nearby Mumbai pincodes (400xxx).",
    },
    {
        "q": "How are scrap rates calculated and finalized?",
        "a": "Our website shows sample indicative per-kg rates for quick estimation. Your final payout is calculated on-site using calibrated digital weighing scales after material inspection.",
    },
    {
        "q": "Is there any pickup fee or minimum scrap weight?",
        "a": "Doorstep pickup is free for standard bookings meeting the minimum weight threshold shown in our settings (typically 5 kg across combined items).",
    },
    {
        "q": "How and when do I receive my payment?",
        "a": "Once our pickup executive verifies the weight and material quality at your doorstep, payment is settled immediately via UPI, Bank Transfer, or Cash.",
    },
    {
        "q": "What types of scrap do you buy?",
        "a": "We buy Newspaper, Cardboard, Books & Paper, Plastic, Iron, Steel, Aluminium, Copper, Brass, E-Waste, Electronic Items, and assorted household or commercial scrap.",
    },
    {
        "q": "Can offices, shops, and housing societies book bulk pickups?",
        "a": "Yes. Offices, retail stores, warehouses, and residential societies in Mumbai can schedule bulk or recurring pickups through our booking form or Contact page.",
    },
]


@main_bp.route("/set-language/<lang>")
def set_language(lang: str):
    if lang in SUPPORTED_LANGUAGES:
        session["lang"] = lang
        if current_user.is_authenticated and not current_user.is_admin:
            current_user.preferred_language = lang
            db.session.commit()
    referrer = request.referrer
    if referrer and referrer.startswith(request.host_url):
        return redirect(referrer)
    return redirect(url_for("main.home"))


@main_bp.route("/")
def home():
    categories = (
        ScrapCategory.query.filter_by(is_active=True)
        .order_by(ScrapCategory.display_order.asc(), ScrapCategory.name.asc())
        .all()
    )
    popular_categories = categories[:8]
    reviews = (
        Review.query.filter_by(is_approved=True)
        .order_by(Review.created_at.desc())
        .limit(4)
        .all()
    )
    total_pickups = PickupRequest.query.filter(PickupRequest.status != "Cancelled").count()
    return render_template(
        "home.html",
        popular_categories=popular_categories,
        all_categories=categories,
        reviews=reviews,
        faqs=FAQ_ITEMS[:4],
        total_pickups=total_pickups,
    )


@main_bp.route("/about")
def about():
    return render_template("about.html", mumbai_areas=MUMBAI_AREAS)


@main_bp.route("/categories")
def categories():
    search = request.args.get("q", "").strip()
    query = ScrapCategory.query.filter_by(is_active=True)
    if search:
        like_term = f"%{search}%"
        query = query.filter(
            ScrapCategory.name.ilike(like_term) | ScrapCategory.description.ilike(like_term)
        )
    all_cats = query.order_by(ScrapCategory.display_order.asc(), ScrapCategory.name.asc()).all()
    return render_template("categories.html", categories=all_cats, search=search)


@main_bp.route("/prices")
def prices():
    search = request.args.get("q", "").strip()
    query = ScrapCategory.query.filter_by(is_active=True)
    if search:
        like_term = f"%{search}%"
        query = query.filter(
            ScrapCategory.name.ilike(like_term) | ScrapCategory.description.ilike(like_term)
        )
    all_cats = query.order_by(ScrapCategory.display_order.asc(), ScrapCategory.name.asc()).all()
    return render_template("prices.html", categories=all_cats, search=search)


@main_bp.route("/calculator")
def calculator():
    categories = (
        ScrapCategory.query.filter_by(is_active=True)
        .order_by(ScrapCategory.display_order.asc(), ScrapCategory.name.asc())
        .all()
    )
    selected_cat_id = request.args.get("category_id", type=int)
    initial_weight = request.args.get("weight", default="10")
    return render_template(
        "calculator.html",
        categories=categories,
        selected_cat_id=selected_cat_id,
        initial_weight=initial_weight,
    )


@main_bp.route("/api/calculate-price", methods=["GET"])
def api_calculate_price():
    category_id = request.args.get("category_id", type=int)
    weight_raw = request.args.get("weight", default="0")
    try:
        weight = Decimal(str(weight_raw))
    except Exception:
        return jsonify({"error": "Invalid weight value."}), 400

    if weight < 0:
        return jsonify({"error": "Weight cannot be negative."}), 400

    category = db.session.get(ScrapCategory, category_id) if category_id else None
    if not category or not category.is_active:
        return jsonify({"error": "Scrap category not found."}), 404

    rate = Decimal(str(category.current_price)).quantize(Decimal("0.01"))
    estimated = (weight * rate).quantize(Decimal("0.01"))
    return jsonify(
        {
            "category_id": category.id,
            "category_name": category.name,
            "unit": category.unit,
            "price_per_kg": float(rate),
            "weight": float(weight),
            "estimated_total": float(estimated),
        }
    )


@main_bp.route("/how-it-works")
def how_it_works():
    return render_template("how_it_works.html")


@main_bp.route("/schedule-pickup", methods=["GET", "POST"])
def schedule_pickup():
    form = PickupBookingForm()
    categories = populate_booking_category_choices(form)

    if request.method == "GET":
        preselect_cat = request.args.get("category_id", type=int)
        preselect_weight = request.args.get("weight", type=float)
        if preselect_cat:
            form.category_id.data = preselect_cat
        if preselect_weight and preselect_weight > 0:
            form.estimated_weight.data = Decimal(str(preselect_weight))
        if not form.preferred_date.data:
            form.preferred_date.data = date.today() + timedelta(days=1)

        if current_user.is_authenticated and not current_user.is_admin:
            form.customer_name.data = current_user.name
            form.email.data = current_user.email
            form.mobile.data = current_user.mobile
            if current_user.address:
                form.pickup_address.data = current_user.address
            if current_user.area:
                form.area.data = current_user.area
            if current_user.pincode:
                form.pincode.data = current_user.pincode

    if form.validate_on_submit():
        files = request.files.getlist("images")
        pickup_req, errors = create_pickup_booking(form, files, current_user)
        if errors:
            for err in errors:
                flash(err, "danger")
        else:
            flash(
                f"Pickup scheduled successfully! Your Booking ID is {pickup_req.booking_id}.",
                "success",
            )
            return redirect(url_for("main.booking_confirmation", booking_id=pickup_req.booking_id))

    category_rates = {c.id: c.current_price for c in categories}
    return render_template(
        "schedule_pickup.html",
        form=form,
        categories=categories,
        category_rates=category_rates,
        mumbai_areas=MUMBAI_AREAS,
    )


@main_bp.route("/booking-confirmation/<booking_id>")
def booking_confirmation(booking_id: str):
    booking = PickupRequest.query.filter_by(booking_id=booking_id).first_or_404()
    # Protect PII: only owning customer, admin, or freshly-created guest booking
    if current_user.is_authenticated and not current_user.is_admin:
        if booking.user_id and booking.user_id != current_user.id:
            flash("You do not have permission to view this booking.", "danger")
            return redirect(url_for("customer.requests"))
    return render_template("booking_confirmation.html", booking=booking)


@main_bp.route("/track", methods=["GET", "POST"])
def track_public():
    booking = None
    booking_id_input = request.values.get("booking_id", "").strip().upper()
    contact_input = request.values.get("contact", "").strip().lower()

    if booking_id_input:
        candidate = PickupRequest.query.filter_by(booking_id=booking_id_input).first()
        if candidate:
            # Allow logged-in owner or admin directly, otherwise verify matching mobile or email
            if current_user.is_authenticated and (
                current_user.is_admin or candidate.user_id == current_user.id
            ):
                booking = candidate
            elif contact_input and (
                contact_input == candidate.mobile.lower()
                or contact_input == candidate.email.lower()
            ):
                booking = candidate
            else:
                flash(
                    "Please enter the registered mobile number or email used during booking to view tracking details.",
                    "warning",
                )
        else:
            flash(f"No pickup booking found with ID '{booking_id_input}'.", "danger")

    return render_template(
        "track_public.html",
        booking=booking,
        booking_id_input=booking_id_input,
        contact_input=contact_input,
    )


@main_bp.route("/contact", methods=["GET", "POST"])
def contact():
    form = ContactForm()
    if request.method == "GET" and current_user.is_authenticated and not current_user.is_admin:
        form.name.data = current_user.name
        form.email.data = current_user.email
        form.mobile.data = current_user.mobile

    if form.validate_on_submit():
        msg = ContactMessage(
            user_id=current_user.id if (current_user.is_authenticated and not current_user.is_admin) else None,
            name=form.name.data.strip(),
            email=form.email.data.strip().lower(),
            mobile=(form.mobile.data or "").strip() or None,
            category=form.category.data,
            subject=form.subject.data.strip(),
            message=form.message.data.strip(),
            status="Open",
        )
        db.session.add(msg)
        db.session.commit()
        flash("Thank you for contacting ScrapKart! Our Mumbai team will respond shortly.", "success")
        return redirect(url_for("main.contact"))

    return render_template("contact.html", form=form)


@main_bp.route("/faq")
def faq():
    return render_template("faq.html", faqs=FAQ_ITEMS)


@main_bp.route("/privacy-policy")
def privacy_policy():
    return render_template("privacy_policy.html")


@main_bp.route("/terms")
def terms():
    return render_template("terms.html")
