"""
Provider Registry
==================
سجل مركزي لمزودي بيانات الرحلات. لإضافة مزود حقيقي جديد مستقبلًا:

1. أنشئ ملفًا جديدًا في providers/ يطبّق FlightProvider (providers/base.py)
2. استورده هنا وأضفه إلى القاموس PROVIDERS (أو أضفه كمزود "كسول" Lazy
   مثل Amadeus أدناه إذا احتاج مفاتيح API قد لا تكون متوفرة دائمًا)
3. لا حاجة لتغيير أي كود آخر في المشروع - جميع الـ endpoints تستخدم
   get_active_providers() تلقائيًا
"""
import os

from providers.mock_provider import MockFlightProvider

PROVIDERS = {
    "mock": MockFlightProvider(),
    # "flynas_api": FlynasProvider(),    # مثال لمزود حقيقي مستقبلًا
}


def _build_amadeus_provider():
    """
    ⚠️ إغلاق مهم: منصة Amadeus Self-Service أُغلقت بالكامل في 17 يوليو
    2026 (توقف التسجيل قبلها بأسابيع). هذا الكود لن يعمل لأي حساب
    مسجّل حديثًا - فقط لعملاء Amadeus Enterprise الحاليين إن وُجدوا.
    المزود الموصى به حاليًا للبيانات الحقيقية هو FlightAPI (انظر أدناه).
    """
    client_id = os.environ.get("AMADEUS_CLIENT_ID", "")
    client_secret = os.environ.get("AMADEUS_CLIENT_SECRET", "")
    if not client_id or not client_secret:
        return None
    from providers.amadeus_provider import AmadeusFlightProvider
    return AmadeusFlightProvider(
        client_id, client_secret, env=os.environ.get("AMADEUS_ENV", "test")
    )


def _build_flightapi_provider():
    """مزود FlightAPI.io - البديل الموصى به بعد إغلاق Amadeus Self-Service.
    خطة مجانية 100 طلب/30 يوم. راجع .env.example للتسجيل."""
    api_key = os.environ.get("FLIGHTAPI_KEY", "")
    if not api_key:
        return None
    from providers.flightapi_provider import FlightAPIProvider
    return FlightAPIProvider(api_key)


def get_provider(key):
    if key == "amadeus":
        amadeus = _build_amadeus_provider()
        if amadeus is not None:
            return amadeus
        return PROVIDERS["mock"]
    if key == "flightapi":
        flightapi = _build_flightapi_provider()
        if flightapi is not None:
            return flightapi
        # لا مفتاح مضبوط بعد -> ارجع تلقائيًا لبيانات تجريبية بدل تعطيل الموقع
        return PROVIDERS["mock"]
    return PROVIDERS.get(key, PROVIDERS["mock"])


def get_active_providers(config_key="mock"):
    """
    يعيد قائمة المزودين المفعّلين حاليًا. لدمج عدة مزودين حقيقيين في
    نفس الوقت مستقبلًا (لجمع نتائج عدة شركات طيران)، عدّل هذه الدالة
    لتعيد أكثر من عنصر.
    """
    provider = get_provider(config_key)
    return [provider]
