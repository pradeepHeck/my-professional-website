"""Internationalization (i18n) support structure for English and future Hindi localization."""

from flask import session

SUPPORTED_LANGUAGES = {
    "en": "English",
    "hi": "हिन्दी (Hindi)",
}

TRANSLATIONS = {
    "en": {
        "brand_name": "ScrapKart",
        "tagline": "Turn Your Scrap Into Cash!",
        "hero_subtitle": (
            "Sell your unwanted scrap materials from the comfort of your home. "
            "Book a pickup and get a fair price."
        ),
        "sell_scrap_now": "Sell Scrap Now",
        "explore_prices": "Explore Scrap Prices",
        "nav_home": "Home",
        "nav_categories": "Categories",
        "nav_prices": "Scrap Prices",
        "nav_calculator": "Calculator",
        "nav_how_it_works": "How It Works",
        "nav_schedule": "Schedule Pickup",
        "nav_about": "About Us",
        "nav_contact": "Contact",
        "nav_login": "Login",
        "nav_register": "Register",
        "nav_dashboard": "Dashboard",
        "nav_logout": "Logout",
        "currency_symbol": "₹",
    },
    "hi": {
        "brand_name": "स्क्रैपकार्ट (ScrapKart)",
        "tagline": "अपने कबाड़ को नकद में बदलें!",
        "hero_subtitle": (
            "घर बैठे अपना अनावश्यक कबाड़ बेचें। पिकअप बुक करें और डिजिटल तौल के साथ उचित मूल्य पाएं।"
        ),
        "sell_scrap_now": "अभी कबाड़ बेचें",
        "explore_prices": "कबाड़ के भाव देखें",
        "nav_home": "होम",
        "nav_categories": "श्रेणियाँ",
        "nav_prices": "कबाड़ के रेट",
        "nav_calculator": "कैलकुलेटर",
        "nav_how_it_works": "यह कैसे काम करता है",
        "nav_schedule": "पिकअप बुक करें",
        "nav_about": "हमारे बारे में",
        "nav_contact": "संपर्क करें",
        "nav_login": "लॉगिन",
        "nav_register": "रजिस्टर करें",
        "nav_dashboard": "डैशबोर्ड",
        "nav_logout": "लॉगआउट",
        "currency_symbol": "₹",
    },
}


def get_current_language() -> str:
    lang = session.get("lang", "en")
    return lang if lang in SUPPORTED_LANGUAGES else "en"


def translate(key: str, default: str | None = None) -> str:
    lang = get_current_language()
    lang_dict = TRANSLATIONS.get(lang, TRANSLATIONS["en"])
    if key in lang_dict:
        return lang_dict[key]
    if key in TRANSLATIONS["en"]:
        return TRANSLATIONS["en"][key]
    return default if default is not None else key
