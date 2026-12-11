import re
from datetime import date

from flask_wtf import FlaskForm
from flask_wtf.file import FileAllowed, MultipleFileField
from wtforms import (
    BooleanField,
    DateField,
    DecimalField,
    HiddenField,
    IntegerField,
    PasswordField,
    SelectField,
    StringField,
    SubmitField,
    TextAreaField,
)
from wtforms.validators import (
    DataRequired,
    Email,
    EqualTo,
    Length,
    NumberRange,
    Optional,
    ValidationError,
)

from app.models import (
    MUMBAI_AREAS,
    PAYMENT_METHODS,
    PAYMENT_STATUSES,
    PICKUP_STATUSES,
    PICKUP_TIME_SLOTS,
)


def validate_indian_mobile(form, field):
    digits = re.sub(r"\D", "", field.data or "")
    if digits.startswith("91") and len(digits) == 12:
        digits = digits[2:]
    if not re.match(r"^[6-9]\d{9}$", digits):
        raise ValidationError("Enter a valid 10-digit Indian mobile number (starting with 6-9).")
    field.data = digits


def validate_mumbai_pincode(form, field):
    pin = (field.data or "").strip()
    if not re.match(r"^40\d{4}$", pin):
        raise ValidationError("Enter a valid 6-digit Mumbai region pincode (starting with 40, e.g., 400053).")
    field.data = pin


def validate_not_past_date(form, field):
    if field.data and field.data < date.today():
        raise ValidationError("Pickup date cannot be in the past.")


class LoginForm(FlaskForm):
    email = StringField("Email Address", validators=[DataRequired(), Email(), Length(max=150)])
    password = PasswordField("Password", validators=[DataRequired(), Length(min=6, max=128)])
    remember_me = BooleanField("Keep me signed in")
    submit = SubmitField("Sign In")


class AdminLoginForm(FlaskForm):
    email = StringField("Admin Email", validators=[DataRequired(), Email(), Length(max=150)])
    password = PasswordField("Password", validators=[DataRequired(), Length(min=6, max=128)])
    remember_me = BooleanField("Remember session")
    submit = SubmitField("Sign In to Admin Panel")


class RegisterForm(FlaskForm):
    name = StringField("Full Name", validators=[DataRequired(), Length(min=2, max=120)])
    email = StringField("Email Address", validators=[DataRequired(), Email(), Length(max=150)])
    mobile = StringField(
        "Mobile Number",
        validators=[DataRequired(), validate_indian_mobile],
    )
    area = SelectField(
        "Mumbai Area",
        choices=[("", "Select your Mumbai area")] + [(a, f"{a} ({p})") for a, p in MUMBAI_AREAS] + [("Other Mumbai Area", "Other Mumbai Area")],
        validators=[Optional()],
    )
    pincode = StringField("Pincode", validators=[Optional(), Length(min=6, max=6), validate_mumbai_pincode])
    address = TextAreaField("Pickup Address (Optional)", validators=[Optional(), Length(max=400)])
    password = PasswordField(
        "Password",
        validators=[
            DataRequired(),
            Length(min=8, max=128, message="Password must be at least 8 characters long."),
        ],
    )
    confirm_password = PasswordField(
        "Confirm Password",
        validators=[DataRequired(), EqualTo("password", message="Passwords must match.")],
    )
    submit = SubmitField("Create Account")


class ForgotPasswordForm(FlaskForm):
    email = StringField("Registered Email Address", validators=[DataRequired(), Email(), Length(max=150)])
    submit = SubmitField("Send Reset Link")


class ResetPasswordForm(FlaskForm):
    password = PasswordField(
        "New Password",
        validators=[DataRequired(), Length(min=8, max=128)],
    )
    confirm_password = PasswordField(
        "Confirm New Password",
        validators=[DataRequired(), EqualTo("password", message="Passwords must match.")],
    )
    submit = SubmitField("Reset Password")


class CustomerProfileForm(FlaskForm):
    name = StringField("Full Name", validators=[DataRequired(), Length(min=2, max=120)])
    mobile = StringField("Mobile Number", validators=[DataRequired(), validate_indian_mobile])
    area = StringField("Area / Locality", validators=[Optional(), Length(max=100)])
    pincode = StringField("Pincode", validators=[Optional(), validate_mumbai_pincode])
    address = TextAreaField("Default Pickup Address", validators=[Optional(), Length(max=500)])
    preferred_language = SelectField(
        "Preferred Language",
        choices=[("en", "English"), ("hi", "हिन्दी (Hindi - Preview)")],
        validators=[DataRequired()],
    )
    submit = SubmitField("Save Profile")


class ChangePasswordForm(FlaskForm):
    current_password = PasswordField("Current Password", validators=[DataRequired()])
    new_password = PasswordField("New Password", validators=[DataRequired(), Length(min=8, max=128)])
    confirm_new_password = PasswordField(
        "Confirm New Password",
        validators=[DataRequired(), EqualTo("new_password", message="New passwords must match.")],
    )
    submit = SubmitField("Update Password")


class PickupBookingForm(FlaskForm):
    customer_name = StringField("Customer Name", validators=[DataRequired(), Length(min=2, max=120)])
    mobile = StringField("Mobile Number", validators=[DataRequired(), validate_indian_mobile])
    email = StringField("Email Address", validators=[DataRequired(), Email(), Length(max=150)])
    pickup_address = TextAreaField(
        "Full Pickup Address (Flat/Building/Street/Landmark)",
        validators=[DataRequired(), Length(min=8, max=500)],
    )
    area = StringField("Area / Locality in Mumbai", validators=[DataRequired(), Length(min=2, max=100)])
    pincode = StringField("Pincode", validators=[DataRequired(), validate_mumbai_pincode])
    category_id = SelectField("Scrap Category", coerce=int, validators=[DataRequired()])
    estimated_weight = DecimalField(
        "Approximate Weight (kg)",
        places=2,
        validators=[
            DataRequired(),
            NumberRange(min=0.5, max=50000, message="Weight must be between 0.5 kg and 50,000 kg."),
        ],
    )
    images = MultipleFileField(
        "Upload Scrap Images (Optional, up to 5 photos: JPG, PNG, WEBP)",
        validators=[
            Optional(),
            FileAllowed(["jpg", "jpeg", "png", "webp"], "Only JPG, JPEG, PNG, and WEBP images are allowed."),
        ],
    )
    preferred_date = DateField(
        "Preferred Pickup Date",
        format="%Y-%m-%d",
        validators=[DataRequired(), validate_not_past_date],
    )
    preferred_time_slot = SelectField(
        "Preferred Time Slot",
        choices=[(slot, slot) for slot in PICKUP_TIME_SLOTS],
        validators=[DataRequired()],
    )
    instructions = TextAreaField(
        "Additional Instructions (Building entry rules, elevator info, mixed items, etc.)",
        validators=[Optional(), Length(max=600)],
    )
    submit = SubmitField("Confirm Pickup Booking")


class ContactForm(FlaskForm):
    name = StringField("Your Name", validators=[DataRequired(), Length(min=2, max=120)])
    email = StringField("Email Address", validators=[DataRequired(), Email(), Length(max=150)])
    mobile = StringField("Mobile Number (Optional)", validators=[Optional(), validate_indian_mobile])
    category = SelectField(
        "Inquiry Type",
        choices=[
            ("General Inquiry", "General Inquiry"),
            ("Pickup Support", "Pickup Support"),
            ("Pricing Query", "Pricing Query"),
            ("Bulk / Corporate", "Bulk / Corporate Pickup"),
            ("Feedback", "Feedback"),
        ],
        validators=[DataRequired()],
    )
    subject = StringField("Subject", validators=[DataRequired(), Length(min=3, max=200)])
    message = TextAreaField("Message", validators=[DataRequired(), Length(min=10, max=2000)])
    submit = SubmitField("Send Message")


class CustomerSupportForm(ContactForm):
    pickup_request_id = SelectField("Related Booking (Optional)", coerce=int, validators=[Optional()])
    submit = SubmitField("Submit Support Request")


class ReviewForm(FlaskForm):
    pickup_request_id = HiddenField("Pickup Request ID")
    reviewer_name = StringField("Display Name", validators=[DataRequired(), Length(min=2, max=120)])
    area = StringField("Mumbai Area", validators=[Optional(), Length(max=100)])
    rating = SelectField(
        "Rating",
        choices=[(5, "5 Stars - Excellent"), (4, "4 Stars - Very Good"), (3, "3 Stars - Good"), (2, "2 Stars - Fair"), (1, "1 Star - Poor")],
        coerce=int,
        validators=[DataRequired()],
    )
    comment = TextAreaField("Your Experience", validators=[DataRequired(), Length(min=10, max=800)])
    submit = SubmitField("Submit Review")


class CategoryForm(FlaskForm):
    name = StringField("Category Name", validators=[DataRequired(), Length(min=2, max=100)])
    name_hi = StringField("Hindi Name (Optional)", validators=[Optional(), Length(max=100)])
    description = TextAreaField("Description", validators=[DataRequired(), Length(min=10, max=500)])
    icon_class = StringField("Bootstrap Icon Class", default="bi-recycle", validators=[DataRequired(), Length(max=80)])
    initial_price = DecimalField(
        "Price Per KG (₹)",
        places=2,
        validators=[Optional(), NumberRange(min=0, max=100000)],
    )
    min_weight_kg = DecimalField(
        "Minimum Weight (kg)",
        places=2,
        default=1.0,
        validators=[Optional(), NumberRange(min=0, max=1000)],
    )
    display_order = IntegerField("Display Order", default=1, validators=[Optional(), NumberRange(min=0, max=999)])
    is_active = BooleanField("Active on Public Site", default=True)
    submit = SubmitField("Save Category")


class PriceUpdateForm(FlaskForm):
    category_id = SelectField("Scrap Category", coerce=int, validators=[DataRequired()])
    price_per_kg = DecimalField(
        "Price Per KG (₹)",
        places=2,
        validators=[DataRequired(), NumberRange(min=0, max=100000)],
    )
    min_weight_kg = DecimalField(
        "Minimum Pickup Weight (kg)",
        places=2,
        default=1.0,
        validators=[DataRequired(), NumberRange(min=0, max=1000)],
    )
    notes = StringField("Rate Note", validators=[Optional(), Length(max=255)])
    submit = SubmitField("Update Rate")


class AdminRequestUpdateForm(FlaskForm):
    status = SelectField(
        "Booking Status",
        choices=[(s, s) for s in PICKUP_STATUSES],
        validators=[DataRequired()],
    )
    verified_weight = DecimalField(
        "Verified Weight (kg)",
        places=2,
        validators=[Optional(), NumberRange(min=0.01, max=100000)],
    )
    final_price = DecimalField(
        "Final Price (₹)",
        places=2,
        validators=[Optional(), NumberRange(min=0, max=10000000)],
    )
    scheduled_date = DateField("Scheduled Pickup Date", format="%Y-%m-%d", validators=[Optional()])
    scheduled_time_slot = SelectField(
        "Scheduled Time Slot",
        choices=[("", "Keep customer preference")] + [(slot, slot) for slot in PICKUP_TIME_SLOTS],
        validators=[Optional()],
    )
    assigned_collector_name = StringField("Assigned Collector Name", validators=[Optional(), Length(max=120)])
    assigned_collector_phone = StringField("Collector Phone", validators=[Optional(), Length(max=20)])
    admin_notes = TextAreaField("Admin / Status Remarks", validators=[Optional(), Length(max=600)])
    submit = SubmitField("Save Booking Update")


class PaymentRecordForm(FlaskForm):
    pickup_request_id = SelectField("Pickup Booking", coerce=int, validators=[DataRequired()])
    amount = DecimalField(
        "Payment Amount (₹)",
        places=2,
        validators=[DataRequired(), NumberRange(min=0, max=10000000)],
    )
    payment_method = SelectField(
        "Payment Method",
        choices=[(m, m) for m in PAYMENT_METHODS],
        validators=[DataRequired()],
    )
    payment_status = SelectField(
        "Payment Status",
        choices=[(s, s) for s in PAYMENT_STATUSES],
        validators=[DataRequired()],
    )
    transaction_reference = StringField("Transaction Reference / Receipt No.", validators=[Optional(), Length(max=100)])
    notes = TextAreaField("Payment Notes", validators=[Optional(), Length(max=400)])
    submit = SubmitField("Record / Update Payment")


class MessageReplyForm(FlaskForm):
    status = SelectField(
        "Ticket Status",
        choices=[("Open", "Open"), ("In Progress", "In Progress"), ("Resolved", "Resolved")],
        validators=[DataRequired()],
    )
    admin_reply = TextAreaField("Admin Reply", validators=[DataRequired(), Length(min=2, max=2000)])
    submit = SubmitField("Send Reply")


class AdminProfileForm(FlaskForm):
    name = StringField("Administrator Name", validators=[DataRequired(), Length(min=2, max=120)])
    email = StringField("Email Address", validators=[DataRequired(), Email(), Length(max=150)])
    mobile = StringField("Mobile Number", validators=[Optional(), Length(max=20)])
    submit = SubmitField("Update Profile")


class WebsiteSettingsForm(FlaskForm):
    business_name = StringField("Business Name", validators=[DataRequired(), Length(max=120)])
    tagline = StringField("Tagline", validators=[DataRequired(), Length(max=200)])
    business_phone = StringField("Business Phone (Configurable)", validators=[DataRequired(), Length(max=30)])
    business_email = StringField("Business Email", validators=[DataRequired(), Email(), Length(max=150)])
    business_address = TextAreaField("Business Address", validators=[DataRequired(), Length(max=500)])
    whatsapp_number = StringField("WhatsApp Number (Country code + digits, e.g. 910000000000)", validators=[DataRequired(), Length(max=20)])
    whatsapp_message = StringField("Default WhatsApp Greeting", validators=[DataRequired(), Length(max=255)])
    google_maps_embed_url = TextAreaField("Google Maps Embed URL", validators=[Optional(), Length(max=600)])
    operating_hours = StringField("Operating Hours", validators=[DataRequired(), Length(max=120)])
    service_city = StringField("Service City", validators=[DataRequired(), Length(max=100)])
    min_pickup_weight_kg = DecimalField("Minimum Doorstep Pickup Weight (kg)", places=2, validators=[DataRequired(), NumberRange(min=0, max=500)])
    pickup_notice = TextAreaField("Pricing & Pickup Notice", validators=[Optional(), Length(max=500)])
    default_language = SelectField("Default Language", choices=[("en", "English"), ("hi", "Hindi")], validators=[DataRequired()])
    submit = SubmitField("Save Website Settings")
