from datetime import date, datetime, timezone
from decimal import Decimal

from flask_login import UserMixin
from sqlalchemy import CheckConstraint
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db


def utc_now() -> datetime:
    """Return current UTC timestamp as naive datetime for SQLite consistency."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


PICKUP_STATUSES = [
    "Pending",
    "Confirmed",
    "Pickup Scheduled",
    "Pickup Assigned",
    "Picked Up",
    "Weight Verified",
    "Price Finalized",
    "Payment Completed",
    "Cancelled",
]

PICKUP_TIME_SLOTS = [
    "Morning (9:00 AM - 12:00 PM)",
    "Afternoon (12:00 PM - 3:00 PM)",
    "Evening (3:00 PM - 6:00 PM)",
    "Late Evening (6:00 PM - 8:00 PM)",
]

PAYMENT_METHODS = ["Cash", "UPI", "Bank Transfer", "Wallet"]
PAYMENT_STATUSES = ["Pending", "Paid", "Failed", "Refunded"]

MUMBAI_AREAS = [
    ("Andheri West", "400053"),
    ("Andheri East", "400069"),
    ("Bandra West", "400050"),
    ("Bandra East", "400051"),
    ("Borivali West", "400092"),
    ("Chembur", "400071"),
    ("Dadar", "400014"),
    ("Goregaon", "400062"),
    ("Ghatkopar", "400077"),
    ("Juhu", "400049"),
    ("Kandivali", "400067"),
    ("Kurla", "400070"),
    ("Lower Parel", "400013"),
    ("Malad West", "400064"),
    ("Mulund", "400080"),
    ("Powai", "400076"),
    ("Santacruz", "400054"),
    ("Vikhroli", "400079"),
    ("Worli", "400018"),
    ("Colaba", "400005"),
]


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False, index=True)
    mobile = db.Column(db.String(15), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(256), nullable=False)
    address = db.Column(db.Text, nullable=True)
    area = db.Column(db.String(100), nullable=True)
    pincode = db.Column(db.String(10), nullable=True)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    preferred_language = db.Column(db.String(5), default="en", nullable=False)
    reset_token_hash = db.Column(db.String(128), nullable=True)
    reset_token_expires_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)
    updated_at = db.Column(db.DateTime, default=utc_now, onupdate=utc_now, nullable=False)

    pickup_requests = db.relationship(
        "PickupRequest",
        back_populates="user",
        lazy="dynamic",
        order_by="PickupRequest.created_at.desc()",
    )
    notifications = db.relationship(
        "Notification",
        back_populates="user",
        cascade="all, delete-orphan",
        lazy="dynamic",
        order_by="Notification.created_at.desc()",
    )
    reviews = db.relationship(
        "Review",
        back_populates="user",
        lazy="dynamic",
    )
    contact_messages = db.relationship(
        "ContactMessage",
        back_populates="user",
        lazy="dynamic",
    )

    @property
    def is_admin(self) -> bool:
        return False

    def get_id(self) -> str:
        return f"user:{self.id}"

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    def unread_notification_count(self) -> int:
        return self.notifications.filter_by(is_read=False).count()

    def __repr__(self) -> str:
        return f"<User {self.id} {self.email}>"


class Admin(UserMixin, db.Model):
    __tablename__ = "admins"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False, index=True)
    mobile = db.Column(db.String(15), nullable=True)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(50), default="super_admin", nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    last_login_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)
    updated_at = db.Column(db.DateTime, default=utc_now, onupdate=utc_now, nullable=False)

    status_updates = db.relationship(
        "PickupStatusHistory",
        back_populates="updated_by_admin",
        lazy="dynamic",
    )
    payments_recorded = db.relationship(
        "Payment",
        back_populates="recorded_by_admin",
        lazy="dynamic",
    )

    @property
    def is_admin(self) -> bool:
        return True

    def get_id(self) -> str:
        return f"admin:{self.id}"

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    def __repr__(self) -> str:
        return f"<Admin {self.id} {self.email}>"


class ScrapCategory(db.Model):
    __tablename__ = "scrap_categories"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    name_hi = db.Column(db.String(100), nullable=True)
    slug = db.Column(db.String(120), unique=True, nullable=False, index=True)
    description = db.Column(db.Text, nullable=False)
    image_path = db.Column(db.String(255), nullable=True)
    icon_class = db.Column(db.String(80), default="bi-recycle", nullable=False)
    unit = db.Column(db.String(20), default="kg", nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    display_order = db.Column(db.Integer, default=0, nullable=False)
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)
    updated_at = db.Column(db.DateTime, default=utc_now, onupdate=utc_now, nullable=False)

    prices = db.relationship(
        "ScrapPrice",
        back_populates="category",
        cascade="all, delete-orphan",
        order_by="ScrapPrice.id.desc()",
        lazy="select",
    )
    pickup_requests = db.relationship(
        "PickupRequest",
        back_populates="category",
        lazy="dynamic",
    )

    @property
    def active_price_record(self):
        for price in self.prices:
            if price.is_active:
                return price
        return self.prices[0] if self.prices else None

    @property
    def current_price(self) -> float:
        record = self.active_price_record
        return float(record.price_per_kg) if record else 0.0

    def __repr__(self) -> str:
        return f"<ScrapCategory {self.name}>"


class ScrapPrice(db.Model):
    __tablename__ = "scrap_prices"
    __table_args__ = (
        CheckConstraint("price_per_kg >= 0", name="ck_scrap_prices_non_negative"),
        CheckConstraint("min_weight_kg >= 0", name="ck_scrap_prices_min_weight"),
    )

    id = db.Column(db.Integer, primary_key=True)
    category_id = db.Column(
        db.Integer,
        db.ForeignKey("scrap_categories.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    price_per_kg = db.Column(db.Numeric(10, 2), nullable=False)
    min_weight_kg = db.Column(db.Numeric(10, 2), default=Decimal("1.00"), nullable=False)
    notes = db.Column(db.String(255), nullable=True)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    effective_date = db.Column(db.Date, default=date.today, nullable=False)
    updated_by_admin_id = db.Column(db.Integer, db.ForeignKey("admins.id"), nullable=True)
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)
    updated_at = db.Column(db.DateTime, default=utc_now, onupdate=utc_now, nullable=False)

    category = db.relationship("ScrapCategory", back_populates="prices")

    def __repr__(self) -> str:
        return f"<ScrapPrice cat={self.category_id} rate={self.price_per_kg}>"


class PickupRequest(db.Model):
    __tablename__ = "pickup_requests"
    __table_args__ = (
        CheckConstraint("estimated_weight > 0", name="ck_pickup_estimated_weight_pos"),
    )

    id = db.Column(db.Integer, primary_key=True)
    booking_id = db.Column(db.String(30), unique=True, nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True, index=True)
    category_id = db.Column(
        db.Integer,
        db.ForeignKey("scrap_categories.id"),
        nullable=False,
        index=True,
    )

    customer_name = db.Column(db.String(120), nullable=False)
    mobile = db.Column(db.String(15), nullable=False)
    email = db.Column(db.String(150), nullable=False)
    pickup_address = db.Column(db.Text, nullable=False)
    area = db.Column(db.String(100), nullable=False)
    pincode = db.Column(db.String(10), nullable=False)

    estimated_weight = db.Column(db.Numeric(10, 2), nullable=False)
    verified_weight = db.Column(db.Numeric(10, 2), nullable=True)
    rate_per_kg_snapshot = db.Column(db.Numeric(10, 2), nullable=False)
    estimated_price = db.Column(db.Numeric(10, 2), nullable=False)
    final_price = db.Column(db.Numeric(10, 2), nullable=True)

    preferred_date = db.Column(db.Date, nullable=False)
    preferred_time_slot = db.Column(db.String(60), nullable=False)
    scheduled_date = db.Column(db.Date, nullable=True)
    scheduled_time_slot = db.Column(db.String(60), nullable=True)
    assigned_collector_name = db.Column(db.String(120), nullable=True)
    assigned_collector_phone = db.Column(db.String(20), nullable=True)

    instructions = db.Column(db.Text, nullable=True)
    admin_notes = db.Column(db.Text, nullable=True)
    status = db.Column(db.String(40), default="Pending", nullable=False, index=True)

    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)
    updated_at = db.Column(db.DateTime, default=utc_now, onupdate=utc_now, nullable=False)

    user = db.relationship("User", back_populates="pickup_requests")
    category = db.relationship("ScrapCategory", back_populates="pickup_requests")
    images = db.relationship(
        "PickupImage",
        back_populates="pickup_request",
        cascade="all, delete-orphan",
        order_by="PickupImage.id.asc()",
    )
    status_history = db.relationship(
        "PickupStatusHistory",
        back_populates="pickup_request",
        cascade="all, delete-orphan",
        order_by="PickupStatusHistory.created_at.asc()",
    )
    payment = db.relationship(
        "Payment",
        back_populates="pickup_request",
        uselist=False,
        cascade="all, delete-orphan",
    )

    @property
    def effective_pickup_date(self) -> date:
        return self.scheduled_date or self.preferred_date

    @property
    def effective_time_slot(self) -> str:
        return self.scheduled_time_slot or self.preferred_time_slot

    @property
    def payment_status_label(self) -> str:
        if self.payment:
            return self.payment.payment_status
        if self.status == "Payment Completed":
            return "Paid"
        if self.status == "Cancelled":
            return "Cancelled"
        return "Pending"

    def __repr__(self) -> str:
        return f"<PickupRequest {self.booking_id} ({self.status})>"


class PickupImage(db.Model):
    __tablename__ = "pickup_images"

    id = db.Column(db.Integer, primary_key=True)
    pickup_request_id = db.Column(
        db.Integer,
        db.ForeignKey("pickup_requests.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    file_path = db.Column(db.String(255), nullable=False)
    original_filename = db.Column(db.String(255), nullable=False)
    file_size_bytes = db.Column(db.Integer, nullable=False)
    uploaded_at = db.Column(db.DateTime, default=utc_now, nullable=False)

    pickup_request = db.relationship("PickupRequest", back_populates="images")


class PickupStatusHistory(db.Model):
    __tablename__ = "pickup_status_history"

    id = db.Column(db.Integer, primary_key=True)
    pickup_request_id = db.Column(
        db.Integer,
        db.ForeignKey("pickup_requests.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    status = db.Column(db.String(40), nullable=False)
    remarks = db.Column(db.Text, nullable=True)
    updated_by_type = db.Column(db.String(20), default="system", nullable=False)
    updated_by_admin_id = db.Column(db.Integer, db.ForeignKey("admins.id"), nullable=True)
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)

    pickup_request = db.relationship("PickupRequest", back_populates="status_history")
    updated_by_admin = db.relationship("Admin", back_populates="status_updates")


class Payment(db.Model):
    __tablename__ = "payments"
    __table_args__ = (CheckConstraint("amount >= 0", name="ck_payment_amount_non_negative"),)

    id = db.Column(db.Integer, primary_key=True)
    pickup_request_id = db.Column(
        db.Integer,
        db.ForeignKey("pickup_requests.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True, index=True)
    amount = db.Column(db.Numeric(10, 2), nullable=False)
    payment_method = db.Column(db.String(40), default="UPI", nullable=False)
    payment_status = db.Column(db.String(30), default="Pending", nullable=False, index=True)
    transaction_reference = db.Column(db.String(100), nullable=True)
    notes = db.Column(db.Text, nullable=True)
    paid_at = db.Column(db.DateTime, nullable=True)
    recorded_by_admin_id = db.Column(db.Integer, db.ForeignKey("admins.id"), nullable=True)
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)
    updated_at = db.Column(db.DateTime, default=utc_now, onupdate=utc_now, nullable=False)

    pickup_request = db.relationship("PickupRequest", back_populates="payment")
    recorded_by_admin = db.relationship("Admin", back_populates="payments_recorded")


class Notification(db.Model):
    __tablename__ = "notifications"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    pickup_request_id = db.Column(
        db.Integer,
        db.ForeignKey("pickup_requests.id", ondelete="SET NULL"),
        nullable=True,
    )
    title = db.Column(db.String(150), nullable=False)
    message = db.Column(db.Text, nullable=False)
    notification_type = db.Column(db.String(40), default="info", nullable=False)
    is_read = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)

    user = db.relationship("User", back_populates="notifications")


class Review(db.Model):
    __tablename__ = "reviews"
    __table_args__ = (CheckConstraint("rating >= 1 AND rating <= 5", name="ck_review_rating_range"),)

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    pickup_request_id = db.Column(
        db.Integer,
        db.ForeignKey("pickup_requests.id", ondelete="SET NULL"),
        nullable=True,
    )
    reviewer_name = db.Column(db.String(120), nullable=False)
    area = db.Column(db.String(100), nullable=True)
    rating = db.Column(db.Integer, nullable=False)
    comment = db.Column(db.Text, nullable=False)
    is_approved = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)

    user = db.relationship("User", back_populates="reviews")


class ContactMessage(db.Model):
    __tablename__ = "contact_messages"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    pickup_request_id = db.Column(
        db.Integer,
        db.ForeignKey("pickup_requests.id", ondelete="SET NULL"),
        nullable=True,
    )
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(150), nullable=False)
    mobile = db.Column(db.String(20), nullable=True)
    subject = db.Column(db.String(200), nullable=False)
    category = db.Column(db.String(50), default="General Inquiry", nullable=False)
    message = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(30), default="Open", nullable=False)
    admin_reply = db.Column(db.Text, nullable=True)
    replied_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)
    updated_at = db.Column(db.DateTime, default=utc_now, onupdate=utc_now, nullable=False)

    user = db.relationship("User", back_populates="contact_messages")


class WebsiteSettings(db.Model):
    __tablename__ = "website_settings"

    id = db.Column(db.Integer, primary_key=True)
    business_name = db.Column(db.String(120), default="ScrapKart", nullable=False)
    tagline = db.Column(db.String(200), default="Turn Your Scrap Into Cash!", nullable=False)
    business_phone = db.Column(db.String(30), default="+91 00000 00000", nullable=False)
    business_email = db.Column(db.String(150), default="contact@scrapkart.example", nullable=False)
    business_address = db.Column(
        db.Text,
        default="Demo Collection Hub, Andheri West, Mumbai, Maharashtra 400053 (Configure in Admin Settings)",
        nullable=False,
    )
    whatsapp_number = db.Column(db.String(20), default="910000000000", nullable=False)
    whatsapp_message = db.Column(
        db.String(255),
        default="Hello ScrapKart! I would like to book a scrap pickup in Mumbai.",
        nullable=False,
    )
    google_maps_embed_url = db.Column(
        db.Text,
        default="https://www.google.com/maps?q=Mumbai,Maharashtra,India&output=embed",
        nullable=True,
    )
    operating_hours = db.Column(db.String(120), default="Mon - Sun: 9:00 AM - 8:00 PM", nullable=False)
    service_city = db.Column(db.String(100), default="Mumbai, Maharashtra, India", nullable=False)
    min_pickup_weight_kg = db.Column(db.Numeric(10, 2), default=Decimal("5.00"), nullable=False)
    pickup_notice = db.Column(
        db.Text,
        default="Displayed rates are sample indicative prices. Final amount is confirmed on-site after digital weighing.",
        nullable=True,
    )
    default_language = db.Column(db.String(5), default="en", nullable=False)
    updated_at = db.Column(db.DateTime, default=utc_now, onupdate=utc_now, nullable=False)

    @classmethod
    def get_settings(cls):
        settings = cls.query.first()
        if not settings:
            settings = cls()
            db.session.add(settings)
            db.session.commit()
        return settings
