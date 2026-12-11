import csv
import io
import os
import re
import secrets
from datetime import datetime
from decimal import Decimal

from flask import current_app
from PIL import Image, UnidentifiedImageError
from werkzeug.utils import secure_filename

from app.models import PickupRequest


STATUS_BADGE_MAP = {
    "Pending": "bg-warning-subtle text-warning-emphasis border border-warning-subtle",
    "Confirmed": "bg-info-subtle text-info-emphasis border border-info-subtle",
    "Pickup Scheduled": "bg-primary-subtle text-primary-emphasis border border-primary-subtle",
    "Pickup Assigned": "bg-indigo-subtle text-primary border border-primary-subtle",
    "Picked Up": "bg-secondary-subtle text-dark border border-secondary-subtle",
    "Weight Verified": "bg-info-subtle text-info-emphasis border border-info",
    "Price Finalized": "bg-success-subtle text-success-emphasis border border-success-subtle",
    "Payment Completed": "bg-success text-white",
    "Cancelled": "bg-danger-subtle text-danger-emphasis border border-danger-subtle",
}

BOOKING_PIPELINE_STEPS = [
    "Pending",
    "Confirmed",
    "Pickup Scheduled",
    "Pickup Assigned",
    "Picked Up",
    "Weight Verified",
    "Price Finalized",
    "Payment Completed",
]


def get_status_badge_class(status: str) -> str:
    return STATUS_BADGE_MAP.get(status, "bg-secondary text-white")


def generate_booking_id() -> str:
    """Generate a unique human-friendly Booking ID like SK-20261211-4821."""
    date_part = datetime.now().strftime("%Y%m%d")
    for _ in range(15):
        rand_num = secrets.randbelow(9000) + 1000
        candidate = f"SK-{date_part}-{rand_num}"
        if not PickupRequest.query.filter_by(booking_id=candidate).first():
            return candidate
    return f"SK-{date_part}-{secrets.token_hex(3).upper()}"


def slugify(value: str) -> str:
    value = value.strip().lower()
    value = re.sub(r"[^a-z0-9\s-]", "", value)
    value = re.sub(r"[\s_-]+", "-", value).strip("-")
    return value or f"category-{secrets.token_hex(3)}"


def allowed_image_file(filename: str) -> bool:
    if not filename or "." not in filename:
        return False
    ext = filename.rsplit(".", 1)[1].lower()
    return ext in current_app.config["ALLOWED_IMAGE_EXTENSIONS"]


def validate_and_save_pickup_images(files, booking_id: str):
    """
    Validate uploaded scrap images using extension check, size cap, and Pillow verification.
    Returns (saved_records_data, error_messages).
    """
    valid_files = [f for f in files if f and f.filename and f.filename.strip()]
    max_files = current_app.config.get("MAX_IMAGES_PER_BOOKING", 5)
    max_size = current_app.config.get("MAX_IMAGE_FILE_SIZE", 5 * 1024 * 1024)

    if len(valid_files) > max_files:
        return [], [f"You can upload at most {max_files} images per pickup request."]

    saved_items = []
    errors = []
    upload_dir = current_app.config["UPLOAD_FOLDER"]
    os.makedirs(upload_dir, exist_ok=True)

    for storage in valid_files:
        orig_name = secure_filename(storage.filename)
        if not allowed_image_file(orig_name):
            errors.append(
                f"'{storage.filename}' has an unsupported format. Allowed: JPG, JPEG, PNG, WEBP."
            )
            continue

        # Read stream size safely
        storage.stream.seek(0, os.SEEK_END)
        file_size = storage.stream.tell()
        storage.stream.seek(0)

        if file_size == 0:
            errors.append(f"'{storage.filename}' is empty.")
            continue
        if file_size > max_size:
            errors.append(
                f"'{storage.filename}' exceeds the 5 MB per-image size limit."
            )
            continue

        # Verify actual image binary structure with Pillow
        try:
            img = Image.open(storage.stream)
            img.verify()
            img_format = (img.format or "").lower()
            if img_format not in {"jpeg", "png", "webp"}:
                errors.append(f"'{storage.filename}' is not a valid JPEG, PNG, or WEBP image.")
                continue
        except (UnidentifiedImageError, OSError, Exception):
            errors.append(f"'{storage.filename}' could not be verified as a valid image file.")
            continue
        finally:
            storage.stream.seek(0)

        ext = "jpg" if img_format == "jpeg" else img_format
        unique_name = f"{booking_id.lower()}_{secrets.token_hex(6)}.{ext}"
        dest_path = os.path.join(upload_dir, unique_name)
        storage.save(dest_path)

        saved_items.append(
            {
                "file_path": f"uploads/pickups/{unique_name}",
                "original_filename": orig_name or unique_name,
                "file_size_bytes": file_size,
            }
        )

    return saved_items, errors


def sanitize_csv_cell(value) -> str:
    """Prevent CSV formula injection in spreadsheet exports."""
    text = "" if value is None else str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return f"'{text}"
    return text


def build_csv_bytes(headers: list[str], rows: list[list]) -> bytes:
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([sanitize_csv_cell(h) for h in headers])
    for row in rows:
        writer.writerow([sanitize_csv_cell(cell) for cell in row])
    return output.getvalue().encode("utf-8-sig")


def format_inr(amount) -> str:
    if amount is None:
        return "—"
    try:
        dec = Decimal(str(amount))
        return f"₹{dec:,.2f}"
    except Exception:
        return f"₹{amount}"
