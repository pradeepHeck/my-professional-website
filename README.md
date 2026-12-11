# ScrapKart — Online Scrap Buying & Recycling Platform (Mumbai)

**Tagline:** *Turn Your Scrap Into Cash!*

ScrapKart is a full-stack Flask web application built for buying recyclable scrap materials across Mumbai, Maharashtra, India. It provides a public storefront, an interactive INR (₹) scrap price calculator, doorstep pickup scheduling with multi-image verification, a 9-stage live tracking pipeline, a Customer Portal, and an Admin Control Center with analytics and CSV reporting.

---

## Features Implemented

### Public Website
- **Home Page** (`/`) — Hero section, trust indicators, popular scrap categories, 4-step workflow, services for households/offices/shops/societies, dynamic customer testimonials, FAQ accordion, and CTA.
- **Scrap Categories** (`/categories`) — 12 seeded categories (Newspaper, Cardboard, Books and Paper, Plastic, Iron, Steel, Aluminium, Copper, Brass, E-Waste, Electronic Items, Other Scrap) with custom SVG artwork, search filter, and one-click *Sell Now*.
- **Scrap Price List** (`/prices`) — Searchable per-kg sample rate directory in Indian Rupees (₹) with minimum pickup weights and disclaimer.
- **Price Calculator** (`/calculator` + `/api/calculate-price`) — Instant single-item calculator plus multi-category basket breakdown.
- **How It Works** (`/how-it-works`), **About Us** (`/about`), **FAQ** (`/faq`), **Privacy Policy** (`/privacy-policy`), **Terms & Conditions** (`/terms`).
- **Schedule Scrap Pickup** (`/schedule-pickup`) — Full validation (10-digit Indian mobile, Mumbai `400xxx` pincodes, non-past pickup date, time slots), live rate estimate, up to 5 verified scrap photos (`JPG`/`JPEG`/`PNG`/`WEBP`), unique Booking ID (`SK-YYYYMMDD-XXXX`), and booking confirmation page.
- **Public Track Pickup** (`/track`) — Look up any booking using Booking ID + registered mobile/email.
- **Contact Us & WhatsApp Integration** (`/contact`) — Persistent inquiry form, configurable business details, floating WhatsApp button, and Google Maps location section.
- **Language Support Structure** (`/set-language/<lang>`) — English (`en`) active with modular translation dictionary (`app/i18n.py`) ready for full Hindi (`hi`) expansion.

### Authentication & Role-Based Security
- Customer Registration (`/auth/register`), Login (`/auth/login`), Logout (`/auth/logout`), Forgot Password (`/auth/forgot-password`), and token-based Password Reset (`/auth/reset-password/<token>`).
- Dedicated Administrator Login (`/auth/admin-login`).
- Salted password hashing via `Werkzeug`, CSRF protection via `Flask-WTF`, ORM query parameterization via `Flask-SQLAlchemy`, HTTP-only session cookies, Pillow binary image verification + 5 MB file limit, and strict `@customer_required` / `@admin_required` access control.

### Customer Panel (`/customer/*`)
- **Dashboard** (`/customer/dashboard`) — Total Requests, Pending Requests, Completed Pickups, Total Earnings (₹), recent bookings, and notifications.
- **Sell Scrap** (`/customer/sell-scrap`) — Auto-filled doorstep booking from profile.
- **My Pickup Requests** (`/customer/requests`) — Search, filter by status, and cancel pending/confirmed pickups.
- **Track Pickup** (`/customer/track`) — 9-stage progress pipeline (`Pending` → `Confirmed` → `Pickup Scheduled` → `Pickup Assigned` → `Picked Up` → `Weight Verified` → `Price Finalized` → `Payment Completed` / `Cancelled`), status history timeline, and post-completion review submission.
- **Price Estimates** (`/customer/estimates`), **Pickup History** (`/customer/history`), **Notifications** (`/customer/notifications`), **Support Tickets** (`/customer/support`), and **My Profile** (`/customer/profile`).

### Admin Panel (`/admin/*`)
- **Admin Dashboard** (`/admin/dashboard`) — 6 KPI cards + Chart.js 7-day request/payout and category-weight charts.
- **Manage Customers** (`/admin/customers`) — Search, view customer activity, activate/deactivate accounts.
- **Manage Pickup Requests** (`/admin/requests`) — Search/filter, inspect uploaded images, confirm/reject, assign schedule & collector, verify weight, finalize price, update status.
- **Manage Scrap Categories & Prices** (`/admin/categories`, `/admin/prices`) — Add, edit, activate/deactivate, safely delete unused categories, and maintain per-kg rate change history.
- **Manage Pickup Scheduling** (`/admin/scheduling`), **Manage Payments** (`/admin/payments`), **Manage Reviews** (`/admin/reviews`), **Manage Contact Messages** (`/admin/messages`).
- **Reports & Analytics** (`/admin/reports`) — Daily, weekly, monthly, category-wise, and customer activity views with sanitized CSV downloads (`/admin/reports/export/<type>`).
- **Admin Profile** (`/admin/profile`) and **Website Settings** (`/admin/settings`).

---

## Project Structure

```text
scrapkart/
├── app/
│   ├── __init__.py
│   ├── decorators.py
│   ├── extensions.py
│   ├── forms.py
│   ├── i18n.py
│   ├── models.py
│   ├── seed.py
│   ├── services.py
│   ├── utils.py
│   ├── routes/
│   │   ├── admin.py
│   │   ├── auth.py
│   │   ├── customer.py
│   │   └── main.py
│   ├── static/
│   │   ├── css/style.css
│   │   ├── js/main.js
│   │   ├── images/
│   │   ├── uploads/pickups/
│   │   └── vendor/
│   └── templates/
│       ├── base.html
│       ├── auth/
│       ├── customer/
│       ├── admin/
│       └── errors/
├── instance/
│   └── scrapkart.db
├── tests/
│   └── test_scrapkart.py
├── config.py
├── requirements.txt
├── run.py
└── README.md
```

---

## Local Setup & Running in Visual Studio Code

1. **Open the `scrapkart` folder** in Visual Studio Code.
2. **Create & activate a virtual environment** (if not already created):
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
3. **Install dependencies**:
   ```powershell
   pip install -r requirements.txt
   ```
4. **Run the application**:
   ```powershell
   python run.py
   ```
   The SQLite database (`instance/scrapkart.db`) and realistic Mumbai sample data will be created automatically on first startup.
5. Open your browser at `http://127.0.0.1:5000`.

---

## Demo Seed Accounts (Local Development Only)

- **Admin Portal** (`/auth/admin-login`):
  - Email: `admin@scrapkart.example`
  - Password: `Admin@1234`
- **Sample Customers** (`/auth/login`):
  - `rahul@example.com` / `Customer@1234`
  - `priya@example.com` / `Customer@1234`
  - `amit@example.com` / `Customer@1234`

> **Important:** Change default credentials, set a strong `SECRET_KEY` environment variable, and update placeholder contact information in **Admin → Website Settings** before deploying to production.

---

## Running Tests

```powershell
pytest tests/test_scrapkart.py -v
```
