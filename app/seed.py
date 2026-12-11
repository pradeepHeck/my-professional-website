from datetime import date, timedelta
from decimal import Decimal

from app.extensions import db
from app.models import (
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


def seed_initial_data() -> None:
    """Populate initial realistic sample data if the database is empty."""
    # Ensure website settings exist
    if WebsiteSettings.query.first() is None:
        settings = WebsiteSettings(
            business_name="ScrapKart",
            tagline="Turn Your Scrap Into Cash!",
            business_phone="+91 00000 00000",
            business_email="contact@scrapkart.example",
            business_address=(
                "Demo Recycling Hub, Andheri West, Mumbai, Maharashtra 400053 "
                "(Update address in Admin Settings)"
            ),
            whatsapp_number="910000000000",
            whatsapp_message="Hello ScrapKart! I would like to schedule a scrap pickup in Mumbai.",
            google_maps_embed_url="https://www.google.com/maps?q=Mumbai,Maharashtra,India&output=embed",
            operating_hours="Mon - Sun: 9:00 AM - 8:00 PM",
            service_city="Mumbai, Maharashtra, India",
            min_pickup_weight_kg=Decimal("5.00"),
            pickup_notice=(
                "Shown rates are sample indicative rates in INR (₹). "
                "Final valuation is confirmed after physical inspection and digital weight verification."
            ),
            default_language="en",
        )
        db.session.add(settings)
        db.session.commit()

    # Seed Admin if none exists
    admin = Admin.query.first()
    if admin is None:
        admin = Admin(
            name="ScrapKart Admin",
            email="admin@scrapkart.example",
            mobile="9800000099",
            role="super_admin",
            is_active=True,
        )
        admin.set_password("Admin@1234")
        db.session.add(admin)
        db.session.commit()

    # Seed 12 Scrap Categories and Sample Prices
    if ScrapCategory.query.first() is None:
        categories_data = [
            (
                "Newspaper",
                "रद्दी अखबार",
                "newspaper",
                "Clean dry newspapers, English/Hindi/Marathi dailies bundled neatly for paper pulp recycling.",
                "bi-newspaper",
                Decimal("15.00"),
                Decimal("5.00"),
            ),
            (
                "Cardboard",
                "गत्ता / कार्टन",
                "cardboard",
                "Flattened corrugated shipping boxes, retail cartons, and brown packaging board.",
                "bi-box-seam",
                Decimal("10.00"),
                Decimal("5.00"),
            ),
            (
                "Books and Paper",
                "किताबें और कागज",
                "books-and-paper",
                "Old textbooks, notebooks, office printouts, magazines, and mixed white/kraft paper.",
                "bi-journal-bookmark",
                Decimal("13.00"),
                Decimal("5.00"),
            ),
            (
                "Plastic",
                "प्लास्टिक",
                "plastic",
                "Clean PET bottles, HDPE containers, plastic crates, buckets, and rigid household plastic.",
                "bi-cup-straw",
                Decimal("14.00"),
                Decimal("3.00"),
            ),
            (
                "Iron",
                "लोहा",
                "iron",
                "Iron rods, grilles, old iron furniture, tin sheets, pipes, and heavy ferrous scrap.",
                "bi-nut",
                Decimal("28.00"),
                Decimal("5.00"),
            ),
            (
                "Steel",
                "स्टील",
                "steel",
                "Stainless steel utensils, kitchenware, railings, sinks, and clean SS fixtures.",
                "bi-tools",
                Decimal("42.00"),
                Decimal("3.00"),
            ),
            (
                "Aluminium",
                "एल्युमिनियम",
                "aluminium",
                "Aluminium window frames, utensils, cables, sheets, and beverage cans.",
                "bi-layers",
                Decimal("115.00"),
                Decimal("2.00"),
            ),
            (
                "Copper",
                "तांबा",
                "copper",
                "Copper wiring, motor windings, pipes, and clean stripped copper conductors.",
                "bi-lightning-charge",
                Decimal("480.00"),
                Decimal("1.00"),
            ),
            (
                "Brass",
                "पीतल",
                "brass",
                "Brass taps, valves, hardware fittings, decorative items, and industrial brass scrap.",
                "bi-award",
                Decimal("330.00"),
                Decimal("1.00"),
            ),
            (
                "E-Waste",
                "ई-कचरा",
                "e-waste",
                "Circuit boards, old routers, keyboards, power supplies, chargers, and IT accessories.",
                "bi-cpu",
                Decimal("35.00"),
                Decimal("2.00"),
            ),
            (
                "Electronic Items",
                "इलेक्ट्रॉनिक सामान",
                "electronic-items",
                "Non-working monitors, printers, microwaves, washing machines, and home appliances.",
                "bi-tv",
                Decimal("45.00"),
                Decimal("3.00"),
            ),
            (
                "Other Scrap",
                "अन्य कबाड़",
                "other-scrap",
                "Mixed recyclable household, shop, or office scrap materials assessed during pickup.",
                "bi-recycle",
                Decimal("12.00"),
                Decimal("5.00"),
            ),
        ]

        for idx, (name, name_hi, slug, desc, icon, rate, min_wt) in enumerate(categories_data, start=1):
            cat = ScrapCategory(
                name=name,
                name_hi=name_hi,
                slug=slug,
                description=desc,
                image_path=f"images/categories/{slug}.svg",
                icon_class=icon,
                unit="kg",
                is_active=True,
                display_order=idx,
            )
            db.session.add(cat)
            db.session.flush()

            price = ScrapPrice(
                category_id=cat.id,
                price_per_kg=rate,
                min_weight_kg=min_wt,
                notes="Sample indicative Mumbai rate",
                is_active=True,
                effective_date=date.today(),
                updated_by_admin_id=admin.id,
            )
            db.session.add(price)
        db.session.commit()

    # Seed Sample Customers
    if User.query.first() is None:
        customers_spec = [
            {
                "name": "Rahul Sharma",
                "email": "rahul@example.com",
                "mobile": "9800000001",
                "address": "Flat 402, Sea Breeze Society, Lokhandwala Road",
                "area": "Andheri West",
                "pincode": "400053",
            },
            {
                "name": "Priya Nair",
                "email": "priya@example.com",
                "mobile": "9800000002",
                "address": "12B, Pali Hill Residency, Off Chapel Road",
                "area": "Bandra West",
                "pincode": "400050",
            },
            {
                "name": "Amit Kulkarni",
                "email": "amit@example.com",
                "mobile": "9800000003",
                "address": "Unit 18, Hiranandani Business Park",
                "area": "Powai",
                "pincode": "400076",
            },
        ]
        created_users = []
        for spec in customers_spec:
            u = User(
                name=spec["name"],
                email=spec["email"],
                mobile=spec["mobile"],
                address=spec["address"],
                area=spec["area"],
                pincode=spec["pincode"],
                is_active=True,
                preferred_language="en",
            )
            u.set_password("Customer@1234")
            db.session.add(u)
            created_users.append(u)
        db.session.commit()

        # Seed realistic sample pickup requests across statuses and recent dates
        categories = {c.slug: c for c in ScrapCategory.query.all()}
        today = date.today()
        now = utc_now()

        sample_bookings = [
            {
                "booking_id": f"SK-{today.strftime('%Y%m%d')}-1001",
                "user": created_users[0],
                "category": categories["newspaper"],
                "est_w": Decimal("24.00"),
                "ver_w": Decimal("25.50"),
                "status": "Payment Completed",
                "pref_date": today - timedelta(days=9),
                "slot": "Morning (9:00 AM - 12:00 PM)",
                "collector": "Suresh Patil",
                "collector_phone": "9800000101",
                "payment_method": "UPI",
                "tx_ref": "UPI-SK-980124",
                "days_ago": 10,
            },
            {
                "booking_id": f"SK-{today.strftime('%Y%m%d')}-1002",
                "user": created_users[1],
                "category": categories["e-waste"],
                "est_w": Decimal("12.00"),
                "ver_w": Decimal("11.80"),
                "status": "Payment Completed",
                "pref_date": today - timedelta(days=5),
                "slot": "Afternoon (12:00 PM - 3:00 PM)",
                "collector": "Vikram Jadhav",
                "collector_phone": "9800000102",
                "payment_method": "Bank Transfer",
                "tx_ref": "IMPS-SK-552310",
                "days_ago": 6,
            },
            {
                "booking_id": f"SK-{today.strftime('%Y%m%d')}-1003",
                "user": created_users[2],
                "category": categories["cardboard"],
                "est_w": Decimal("85.00"),
                "ver_w": Decimal("88.00"),
                "status": "Price Finalized",
                "pref_date": today - timedelta(days=1),
                "slot": "Evening (3:00 PM - 6:00 PM)",
                "collector": "Suresh Patil",
                "collector_phone": "9800000101",
                "payment_method": "UPI",
                "tx_ref": None,
                "days_ago": 2,
            },
            {
                "booking_id": f"SK-{today.strftime('%Y%m%d')}-1004",
                "user": created_users[0],
                "category": categories["copper"],
                "est_w": Decimal("6.50"),
                "ver_w": None,
                "status": "Pickup Assigned",
                "pref_date": today + timedelta(days=1),
                "slot": "Morning (9:00 AM - 12:00 PM)",
                "collector": "Mahesh Sawant",
                "collector_phone": "9800000103",
                "payment_method": None,
                "tx_ref": None,
                "days_ago": 1,
            },
            {
                "booking_id": f"SK-{today.strftime('%Y%m%d')}-1005",
                "user": created_users[1],
                "category": categories["aluminium"],
                "est_w": Decimal("15.00"),
                "ver_w": None,
                "status": "Pending",
                "pref_date": today + timedelta(days=2),
                "slot": "Afternoon (12:00 PM - 3:00 PM)",
                "collector": None,
                "collector_phone": None,
                "payment_method": None,
                "tx_ref": None,
                "days_ago": 0,
            },
            {
                "booking_id": f"SK-{today.strftime('%Y%m%d')}-1006",
                "user": created_users[2],
                "category": categories["iron"],
                "est_w": Decimal("40.00"),
                "ver_w": None,
                "status": "Cancelled",
                "pref_date": today - timedelta(days=3),
                "slot": "Morning (9:00 AM - 12:00 PM)",
                "collector": None,
                "collector_phone": None,
                "payment_method": None,
                "tx_ref": None,
                "days_ago": 4,
            },
        ]

        for item in sample_bookings:
            u = item["user"]
            cat = item["category"]
            rate = Decimal(str(cat.current_price))
            est_price = (item["est_w"] * rate).quantize(Decimal("0.01"))
            final_price = (
                (item["ver_w"] * rate).quantize(Decimal("0.01"))
                if item["ver_w"] is not None
                else None
            )
            created_ts = now - timedelta(days=item["days_ago"])

            req = PickupRequest(
                booking_id=item["booking_id"],
                user_id=u.id,
                category_id=cat.id,
                customer_name=u.name,
                mobile=u.mobile,
                email=u.email,
                pickup_address=u.address,
                area=u.area,
                pincode=u.pincode,
                estimated_weight=item["est_w"],
                verified_weight=item["ver_w"],
                rate_per_kg_snapshot=rate,
                estimated_price=est_price,
                final_price=final_price,
                preferred_date=item["pref_date"],
                preferred_time_slot=item["slot"],
                scheduled_date=item["pref_date"] if item["status"] != "Pending" else None,
                scheduled_time_slot=item["slot"] if item["status"] != "Pending" else None,
                assigned_collector_name=item["collector"],
                assigned_collector_phone=item["collector_phone"],
                instructions="Please call 15 minutes before reaching the society gate.",
                status=item["status"],
                created_at=created_ts,
                updated_at=created_ts,
            )
            db.session.add(req)
            db.session.flush()

            # Build status history trail
            trail = ["Pending"]
            if item["status"] == "Cancelled":
                trail.append("Cancelled")
            elif item["status"] == "Pickup Assigned":
                trail.extend(["Confirmed", "Pickup Scheduled", "Pickup Assigned"])
            elif item["status"] == "Price Finalized":
                trail.extend(
                    [
                        "Confirmed",
                        "Pickup Scheduled",
                        "Pickup Assigned",
                        "Picked Up",
                        "Weight Verified",
                        "Price Finalized",
                    ]
                )
            elif item["status"] == "Payment Completed":
                trail.extend(
                    [
                        "Confirmed",
                        "Pickup Scheduled",
                        "Pickup Assigned",
                        "Picked Up",
                        "Weight Verified",
                        "Price Finalized",
                        "Payment Completed",
                    ]
                )

            for step_idx, st in enumerate(trail):
                db.session.add(
                    PickupStatusHistory(
                        pickup_request_id=req.id,
                        status=st,
                        remarks=f"Status updated to {st}.",
                        updated_by_type="customer" if step_idx == 0 else "admin",
                        updated_by_admin_id=None if step_idx == 0 else admin.id,
                        created_at=created_ts + timedelta(hours=step_idx),
                    )
                )

            if item["status"] == "Payment Completed":
                db.session.add(
                    Payment(
                        pickup_request_id=req.id,
                        user_id=u.id,
                        amount=final_price,
                        payment_method=item["payment_method"],
                        payment_status="Paid",
                        transaction_reference=item["tx_ref"],
                        notes="Settled via instant pickup payout.",
                        paid_at=created_ts + timedelta(hours=8),
                        recorded_by_admin_id=admin.id,
                    )
                )
            elif item["status"] == "Price Finalized":
                db.session.add(
                    Payment(
                        pickup_request_id=req.id,
                        user_id=u.id,
                        amount=final_price,
                        payment_method=item["payment_method"],
                        payment_status="Pending",
                        notes="Awaiting payout settlement confirmation.",
                        recorded_by_admin_id=admin.id,
                    )
                )

        # Sample Notifications
        db.session.add_all(
            [
                Notification(
                    user_id=created_users[0].id,
                    title="Pickup Assigned",
                    message=(
                        f"Collector Suresh/Mahesh has been assigned for your pickup "
                        f"{sample_bookings[3]['booking_id']}."
                    ),
                    notification_type="status",
                    is_read=False,
                ),
                Notification(
                    user_id=created_users[0].id,
                    title="Payment Completed",
                    message=(
                        f"Your payout for {sample_bookings[0]['booking_id']} has been completed via UPI."
                    ),
                    notification_type="payment",
                    is_read=True,
                ),
                Notification(
                    user_id=created_users[1].id,
                    title="Pickup Request Received",
                    message=(
                        f"We received your booking {sample_bookings[4]['booking_id']} for Aluminium."
                    ),
                    notification_type="booking",
                    is_read=False,
                ),
            ]
        )

        # Sample Approved Reviews
        db.session.add_all(
            [
                Review(
                    user_id=created_users[0].id,
                    reviewer_name="Rahul Sharma",
                    area="Andheri West, Mumbai",
                    rating=5,
                    comment=(
                        "Super smooth doorstep pickup! Digital scale was accurate to the gram "
                        "and I received UPI payment before the van even left our building."
                    ),
                    is_approved=True,
                ),
                Review(
                    user_id=created_users[1].id,
                    reviewer_name="Priya Nair",
                    area="Bandra West, Mumbai",
                    rating=5,
                    comment=(
                        "Booked an e-waste and newspaper pickup online in under two minutes. "
                        "Very polite staff and transparent per-kg pricing."
                    ),
                    is_approved=True,
                ),
                Review(
                    user_id=created_users[2].id,
                    reviewer_name="Amit Kulkarni",
                    area="Powai, Mumbai",
                    rating=5,
                    comment=(
                        "We clear our office cardboard and printer scrap every month through ScrapKart. "
                        "Reliable scheduling and instant digital receipts."
                    ),
                    is_approved=True,
                ),
                Review(
                    reviewer_name="Sneha Deshmukh",
                    area="Dadar, Mumbai",
                    rating=4,
                    comment=(
                        "Much better than haggling with local kabadiwalas. The price calculator gave "
                        "a clear estimate right upfront."
                    ),
                    is_approved=True,
                ),
            ]
        )

        # Sample Contact Messages
        db.session.add_all(
            [
                ContactMessage(
                    user_id=created_users[2].id,
                    name="Amit Kulkarni",
                    email="amit@example.com",
                    mobile="9800000003",
                    subject="Monthly corporate office recycling tie-up",
                    category="Bulk / Corporate",
                    message="We generate roughly 120 kg of cardboard and paper monthly in Powai. Can we schedule recurring pickups?",
                    status="Resolved",
                    admin_reply="Yes! We offer dedicated weekly and monthly B2B pickup slots in Powai with GST invoicing.",
                    replied_at=now - timedelta(days=1),
                ),
                ContactMessage(
                    name="Rohan Mehta",
                    email="rohan.mehta@example.com",
                    mobile="9800000010",
                    subject="Society weekend scrap collection drive",
                    category="General Inquiry",
                    message="Our housing society in Goregaon wants to organize an e-waste collection drive next Sunday.",
                    status="Open",
                ),
            ]
        )

        db.session.commit()
