import io
import os
import re
import sys
from datetime import date, timedelta

import pytest
from PIL import Image

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app import create_app
from app.extensions import db
from app.models import (
    Admin,
    ContactMessage,
    Notification,
    Payment,
    PickupRequest,
    Review,
    ScrapCategory,
    User,
    WebsiteSettings,
)


def extract_csrf_token(html_bytes: bytes) -> str:
    html = html_bytes.decode("utf-8", errors="ignore")
    match = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', html)
    assert match, "CSRF token not found in HTML form"
    return match.group(1)


def make_test_png_bytes() -> io.BytesIO:
    buf = io.BytesIO()
    img = Image.new("RGB", (40, 40), color=(21, 128, 61))
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf


@pytest.fixture()
def app(tmp_path):
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    application = create_app("testing", seed_db=True)
    application.config["UPLOAD_FOLDER"] = str(upload_dir)
    yield application
    with application.app_context():
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


def login_customer(client, email="rahul@example.com", password="Customer@1234"):
    page = client.get("/auth/login")
    token = extract_csrf_token(page.data)
    return client.post(
        "/auth/login",
        data={"csrf_token": token, "email": email, "password": password},
        follow_redirects=True,
    )


def login_admin(client, email="admin@scrapkart.example", password="Admin@1234"):
    page = client.get("/auth/admin-login")
    token = extract_csrf_token(page.data)
    return client.post(
        "/auth/admin-login",
        data={"csrf_token": token, "email": email, "password": password},
        follow_redirects=True,
    )


def test_public_pages_render_and_seed_counts(app, client):
    public_urls = [
        "/",
        "/about",
        "/categories",
        "/prices",
        "/calculator",
        "/how-it-works",
        "/schedule-pickup",
        "/track",
        "/contact",
        "/faq",
        "/privacy-policy",
        "/terms",
        "/auth/login",
        "/auth/register",
        "/auth/forgot-password",
        "/auth/admin-login",
    ]
    for url in public_urls:
        resp = client.get(url)
        assert resp.status_code == 200, f"Expected 200 on {url}, got {resp.status_code}"

    with app.app_context():
        assert ScrapCategory.query.count() == 12
        assert Admin.query.count() == 1
        assert User.query.count() == 3
        assert PickupRequest.query.count() >= 6


def test_language_switch_and_price_calculator_api(app, client):
    lang_resp = client.get("/set-language/hi", follow_redirects=True)
    assert lang_resp.status_code == 200
    assert "अपने कबाड़ को नकद में बदलें".encode("utf-8") in lang_resp.data

    client.get("/set-language/en", follow_redirects=True)

    with app.app_context():
        newspaper = ScrapCategory.query.filter_by(slug="newspaper").first()
        cat_id = newspaper.id

    api_resp = client.get(f"/api/calculate-price?category_id={cat_id}&weight=20")
    assert api_resp.status_code == 200
    payload = api_resp.get_json()
    assert payload["category_name"] == "Newspaper"
    assert payload["price_per_kg"] == 15.0
    assert payload["estimated_total"] == 300.0

    bad_resp = client.get(f"/api/calculate-price?category_id={cat_id}&weight=-5")
    assert bad_resp.status_code == 400


def test_customer_registration_password_hashing_and_reset_flow(app, client):
    reg_page = client.get("/auth/register")
    token = extract_csrf_token(reg_page.data)

    resp = client.post(
        "/auth/register",
        data={
            "csrf_token": token,
            "name": "Meera Joshi",
            "email": "meera@example.com",
            "mobile": "9811122233",
            "area": "Dadar",
            "pincode": "400014",
            "address": "104 Shivaji Park Road",
            "password": "StrongPass@99",
            "confirm_password": "StrongPass@99",
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert b"Customer Dashboard" in resp.data

    with app.app_context():
        meera = User.query.filter_by(email="meera@example.com").first()
        assert meera is not None
        assert meera.password_hash != "StrongPass@99"
        assert meera.check_password("StrongPass@99")

    # Logout and test forgot/reset password
    client.get("/auth/logout", follow_redirects=True)
    fp_page = client.get("/auth/forgot-password")
    fp_token = extract_csrf_token(fp_page.data)
    fp_resp = client.post(
        "/auth/forgot-password",
        data={"csrf_token": fp_token, "email": "meera@example.com"},
        follow_redirects=True,
    )
    assert fp_resp.status_code == 200
    match = re.search(r"/auth/reset-password/([A-Za-z0-9_-]+)", fp_resp.data.decode("utf-8"))
    assert match, "Expected dev reset link in forgot-password response"
    reset_url = f"/auth/reset-password/{match.group(1)}"

    rp_page = client.get(reset_url)
    rp_token = extract_csrf_token(rp_page.data)
    rp_resp = client.post(
        reset_url,
        data={
            "csrf_token": rp_token,
            "password": "NewStrongPass@100",
            "confirm_password": "NewStrongPass@100",
        },
        follow_redirects=True,
    )
    assert rp_resp.status_code == 200
    assert b"updated" in rp_resp.data

    with app.app_context():
        meera = User.query.filter_by(email="meera@example.com").first()
        assert meera.check_password("NewStrongPass@100")


def test_rbac_protection_and_csrf(client):
    assert client.get("/customer/dashboard").status_code == 302
    assert client.get("/admin/dashboard").status_code == 302

    login_customer(client)
    assert client.get("/admin/dashboard").status_code == 403
    assert client.get("/admin/settings").status_code == 403
    assert client.post("/customer/notifications/read-all", data={}).status_code == 400


def test_booking_with_image_upload_validation_and_tracking(app, client):
    login_customer(client)
    sell_page = client.get("/customer/sell-scrap")
    assert sell_page.status_code == 200
    token = extract_csrf_token(sell_page.data)

    with app.app_context():
        copper = ScrapCategory.query.filter_by(slug="copper").first()
        copper_id = copper.id

    # 1. Fake executable masquerading as jpg must be rejected
    fake_file = (io.BytesIO(b"MZ_NOT_AN_IMAGE"), "malware.jpg")
    bad_upload_resp = client.post(
        "/customer/sell-scrap",
        data={
            "csrf_token": token,
            "customer_name": "Rahul Sharma",
            "mobile": "9800000001",
            "email": "rahul@example.com",
            "pickup_address": "Flat 402, Sea Breeze Society, Andheri West",
            "area": "Andheri West",
            "pincode": "400053",
            "category_id": str(copper_id),
            "estimated_weight": "5.00",
            "preferred_date": (date.today() + timedelta(days=1)).isoformat(),
            "preferred_time_slot": "Morning (9:00 AM - 12:00 PM)",
            "images": fake_file,
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert bad_upload_resp.status_code == 200
    assert b"could not be verified as a valid image" in bad_upload_resp.data

    # 2. Valid PNG upload succeeds
    valid_png = (make_test_png_bytes(), "copper_wires.png")
    sell_page = client.get("/customer/sell-scrap")
    token = extract_csrf_token(sell_page.data)
    ok_resp = client.post(
        "/customer/sell-scrap",
        data={
            "csrf_token": token,
            "customer_name": "Rahul Sharma",
            "mobile": "9800000001",
            "email": "rahul@example.com",
            "pickup_address": "Flat 402, Sea Breeze Society, Andheri West",
            "area": "Andheri West",
            "pincode": "400053",
            "category_id": str(copper_id),
            "estimated_weight": "4.00",
            "preferred_date": (date.today() + timedelta(days=1)).isoformat(),
            "preferred_time_slot": "Morning (9:00 AM - 12:00 PM)",
            "instructions": "Call before arrival",
            "images": valid_png,
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert ok_resp.status_code == 200
    assert b"Booking ID" in ok_resp.data

    with app.app_context():
        booking = PickupRequest.query.filter_by(instructions="Call before arrival").first()
        assert booking is not None
        booking_id = booking.booking_id
        assert float(booking.estimated_price) == 1920.0
        assert len(booking.images) == 1
        assert os.path.exists(
            os.path.join(app.config["UPLOAD_FOLDER"], os.path.basename(booking.images[0].file_path))
        )

    for cust_url in [
        "/customer/dashboard",
        "/customer/profile",
        "/customer/requests",
        "/customer/track",
        f"/customer/track/{booking_id}",
        "/customer/estimates",
        "/customer/history",
        "/customer/notifications",
        "/customer/support",
    ]:
        r = client.get(cust_url)
        assert r.status_code == 200, f"Customer route {cust_url} returned {r.status_code}"

    # Customer cancels the newly created booking
    track_page = client.get(f"/customer/track/{booking_id}")
    cancel_token = extract_csrf_token(track_page.data)
    cancel_resp = client.post(
        f"/customer/requests/{booking_id}/cancel",
        data={"csrf_token": cancel_token},
        follow_redirects=True,
    )
    assert cancel_resp.status_code == 200
    assert b"Cancelled" in cancel_resp.data


def test_public_guest_booking_and_verified_tracking(app, client):
    page = client.get("/schedule-pickup")
    token = extract_csrf_token(page.data)

    with app.app_context():
        plastic = ScrapCategory.query.filter_by(slug="plastic").first()
        plastic_id = plastic.id

    resp = client.post(
        "/schedule-pickup",
        data={
            "csrf_token": token,
            "customer_name": "Guest Seller",
            "mobile": "9822334455",
            "email": "guest.mumbai@example.com",
            "pickup_address": "Shop 5, Linking Road, Bandra West",
            "area": "Bandra West",
            "pincode": "400050",
            "category_id": str(plastic_id),
            "estimated_weight": "10.00",
            "preferred_date": (date.today() + timedelta(days=1)).isoformat(),
            "preferred_time_slot": "Evening (3:00 PM - 6:00 PM)",
            "instructions": "Guest pickup test",
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert b"Pickup Request Confirmed!" in resp.data

    with app.app_context():
        guest_req = PickupRequest.query.filter_by(email="guest.mumbai@example.com").first()
        assert guest_req is not None
        bid = guest_req.booking_id

    # Tracking without matching contact prompts verification
    unverified = client.get(f"/track?booking_id={bid}&contact=wrong@example.com")
    assert b"Please enter the registered mobile number or email" in unverified.data

    # Tracking with matching mobile succeeds
    verified = client.get(f"/track?booking_id={bid}&contact=9822334455")
    assert verified.status_code == 200
    assert bid.encode("utf-8") in verified.data


def test_admin_end_to_end_workflows_and_csv_reports(app, client):
    login_admin(client)

    admin_pages = [
        "/admin/dashboard",
        "/admin/customers",
        "/admin/requests",
        "/admin/categories",
        "/admin/prices",
        "/admin/scheduling",
        "/admin/payments",
        "/admin/reviews",
        "/admin/messages",
        "/admin/reports",
        "/admin/profile",
        "/admin/settings",
    ]
    for url in admin_pages:
        resp = client.get(url)
        assert resp.status_code == 200, f"Admin route {url} failed with {resp.status_code}"

    # 1. Category creation + price update
    cat_page = client.get("/admin/categories")
    c_token = extract_csrf_token(cat_page.data)
    cat_resp = client.post(
        "/admin/categories",
        data={
            "csrf_token": c_token,
            "name": "Mixed Glass",
            "name_hi": "कांच",
            "description": "Clean intact glass bottles and jars sorted by color.",
            "initial_price": "4.50",
            "min_weight_kg": "10.00",
            "icon_class": "bi-cup",
            "display_order": "13",
            "is_active": "y",
        },
        follow_redirects=True,
    )
    assert cat_resp.status_code == 200
    assert b"Mixed Glass" in cat_resp.data

    with app.app_context():
        mg = ScrapCategory.query.filter_by(name="Mixed Glass").first()
        assert mg is not None
        assert mg.current_price == 4.5

    # 2. Update a booking through admin workflow -> Payment Completed
    with app.app_context():
        pending_req = PickupRequest.query.filter_by(status="Pending").first()
        assert pending_req is not None
        req_id = pending_req.id

    detail_page = client.get(f"/admin/requests/{req_id}")
    token = extract_csrf_token(detail_page.data)
    upd_resp = client.post(
        f"/admin/requests/{req_id}",
        data={
            "csrf_token": token,
            "status": "Payment Completed",
            "verified_weight": "16.00",
            "final_price": "1840.00",
            "scheduled_date": date.today().isoformat(),
            "scheduled_time_slot": "Afternoon (12:00 PM - 3:00 PM)",
            "assigned_collector_name": "Suresh Patil",
            "assigned_collector_phone": "9800000101",
            "admin_notes": "Digital weight verified at doorstep.",
        },
        follow_redirects=True,
    )
    assert upd_resp.status_code == 200
    assert b"updated successfully" in upd_resp.data

    with app.app_context():
        updated = db.session.get(PickupRequest, req_id)
        assert updated.status == "Payment Completed"
        assert float(updated.final_price) == 1840.0
        assert updated.payment is not None
        assert updated.payment.payment_status == "Paid"

    # 3. Admin replies to an open contact message
    msg_page = client.get("/admin/messages")
    m_token = extract_csrf_token(msg_page.data)
    with app.app_context():
        open_msg = ContactMessage.query.filter_by(status="Open").first()
        open_msg_id = open_msg.id
    msg_resp = client.post(
        "/admin/messages",
        data={
            "csrf_token": m_token,
            "message_id": str(open_msg_id),
            "status": "Resolved",
            "admin_reply": "Yes, we can arrange a Sunday society collection van!",
        },
        follow_redirects=True,
    )
    assert msg_resp.status_code == 200
    assert b"Reply sent" in msg_resp.data

    # 4. Update WebsiteSettings and verify reflected on Contact page
    settings_page = client.get("/admin/settings")
    s_token = extract_csrf_token(settings_page.data)
    s_resp = client.post(
        "/admin/settings",
        data={
            "csrf_token": s_token,
            "business_name": "ScrapKart",
            "tagline": "Turn Your Scrap Into Cash!",
            "business_phone": "+91 00000 11111",
            "business_email": "help@scrapkart.example",
            "business_address": "Demo Hub, Bandra West, Mumbai 400050",
            "whatsapp_number": "910000011111",
            "whatsapp_message": "Hello Mumbai Team!",
            "google_maps_embed_url": "https://www.google.com/maps?q=Bandra,Mumbai&output=embed",
            "operating_hours": "Mon - Sun: 8:00 AM - 8:00 PM",
            "service_city": "Mumbai, Maharashtra, India",
            "min_pickup_weight_kg": "5.00",
            "pickup_notice": "Sample rates notice.",
            "default_language": "en",
        },
        follow_redirects=True,
    )
    assert s_resp.status_code == 200
    assert b"+91 00000 11111" in client.get("/contact").data

    # 5. Test all 5 CSV exports
    for rtype in ["daily", "weekly", "monthly", "category", "customers"]:
        csv_resp = client.get(f"/admin/reports/export/{rtype}")
        assert csv_resp.status_code == 200
        assert "text/csv" in csv_resp.content_type
        assert len(csv_resp.data) > 20

    # 6. Deactivate a customer and verify they cannot log in
    with app.app_context():
        amit = User.query.filter_by(email="amit@example.com").first()
        amit_id = amit.id
    cust_page = client.get(f"/admin/customers/{amit_id}")
    t_token = extract_csrf_token(cust_page.data)
    client.post(
        f"/admin/customers/{amit_id}/toggle-status",
        data={"csrf_token": t_token},
        follow_redirects=True,
    )
    client.get("/auth/logout", follow_redirects=True)
    deactivated_login = login_customer(client, email="amit@example.com", password="Customer@1234")
    assert b"deactivated" in deactivated_login.data
