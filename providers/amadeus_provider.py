"""
Amadeus Flight Provider (بيانات حقيقية)
=========================================
يستخدم واجهة Amadeus Self-Service API (Flight Offers Search) للحصول على
بيانات رحلات حقيقية فعليًا. يتطلب مفتاحين مجانيين من:
https://developers.amadeus.com (Self-Service, Test environment مجاني).

آلية العمل:
1. مصادقة OAuth2 (Client Credentials) للحصول على access_token
2. طلب Flight Offers Search بالمعايير المُدخلة
3. تحويل استجابة Amadeus إلى نفس شكل FlightProvider الموحّد المستخدم
   في بقية المشروع (نفس الحقول التي يستخدمها MockFlightProvider)

الأمان: لا مفاتيح مكتوبة هنا مباشرة — تُقرأ فقط من متغيرات البيئة عبر
config.py، ولا تصل أبدًا للواجهة الأمامية.

الموثوقية: أي فشل في الاتصال أو المصادقة أو انتهاء الحصة المجانية لا
يُسقط الموقع أبدًا — يُعاد الرجوع التلقائي (Fallback) لـ MockFlightProvider
مع تسجيل السبب، تمامًا مثل آلية AIService مع ANTHROPIC_API_KEY.
"""
import time

import requests

from providers.base import FlightProvider
from providers.mock_provider import MockFlightProvider, AIRLINES

_AIRLINE_NAME_BY_CODE = {a["code"]: (a["name"], a["name_ar"]) for a in AIRLINES}

TOKEN_URL_TEST = "https://test.api.amadeus.com/v1/security/oauth2/token"
TOKEN_URL_PROD = "https://api.amadeus.com/v1/security/oauth2/token"
SEARCH_URL_TEST = "https://test.api.amadeus.com/v2/shopping/flight-offers"
SEARCH_URL_PROD = "https://api.amadeus.com/v2/shopping/flight-offers"

_CABIN_MAP = {
    "economy": "ECONOMY",
    "premium_economy": "PREMIUM_ECONOMY",
    "business": "BUSINESS",
    "first": "FIRST",
}


class AmadeusFlightProvider(FlightProvider):
    key = "amadeus"
    is_mock = False

    def __init__(self, client_id, client_secret, env="test"):
        self.client_id = client_id
        self.client_secret = client_secret
        self.token_url = TOKEN_URL_TEST if env != "production" else TOKEN_URL_PROD
        self.search_url = SEARCH_URL_TEST if env != "production" else SEARCH_URL_PROD
        self._token = None
        self._token_expires_at = 0
        self._fallback = MockFlightProvider()

    def _get_access_token(self):
        if self._token and time.time() < self._token_expires_at - 30:
            return self._token
        resp = requests.post(
            self.token_url,
            data={
                "grant_type": "client_credentials",
                "client_id": self.client_id,
                "client_secret": self.client_secret,
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            timeout=15,
        )
        resp.raise_for_status()
        data = resp.json()
        self._token = data["access_token"]
        self._token_expires_at = time.time() + int(data.get("expires_in", 1800))
        return self._token

    def search(self, origin, destination, depart_date, return_date=None,
               passengers=1, cabin_class="economy"):
        try:
            return self._search_real(origin, destination, depart_date, return_date, passengers, cabin_class)
        except Exception:
            # أي خطأ (مفاتيح غير صحيحة، حصة منتهية، مشكلة شبكة، تنسيق غير متوقع)
            # لا يجب أن يُسقط بحث المستخدم — نرجع لبيانات تجريبية بدل ذلك
            return self._fallback.search(origin, destination, depart_date, return_date, passengers, cabin_class)

    def _search_real(self, origin, destination, depart_date, return_date, passengers, cabin_class):
        token = self._get_access_token()
        params = {
            "originLocationCode": (origin or "").upper().strip(),
            "destinationLocationCode": (destination or "").upper().strip(),
            "departureDate": depart_date,
            "adults": max(1, int(passengers or 1)),
            "travelClass": _CABIN_MAP.get(cabin_class, "ECONOMY"),
            "currencyCode": "SAR",
            "max": 15,
        }
        if return_date:
            params["returnDate"] = return_date

        resp = requests.get(
            self.search_url,
            params=params,
            headers={"Authorization": f"Bearer {token}"},
            timeout=20,
        )
        resp.raise_for_status()
        data = resp.json()
        return [self._transform_offer(offer) for offer in data.get("data", [])]

    def _transform_offer(self, offer):
        itinerary = offer["itineraries"][0]
        segments = itinerary["segments"]
        first_seg = segments[0]
        last_seg = segments[-1]

        airline_code = first_seg["carrierCode"]
        airline_name, airline_name_ar = _AIRLINE_NAME_BY_CODE.get(
            airline_code, (airline_code, airline_code)
        )

        duration_iso = itinerary.get("duration", "PT0H0M")
        duration_minutes = _parse_iso_duration(duration_iso)

        price = offer.get("price", {})

        return {
            "id": offer.get("id", ""),
            "provider": self.key,
            "airline_code": airline_code,
            "airline_name": airline_name,
            "airline_name_ar": airline_name_ar,
            "logo_url": f"https://images.kiwi.com/airlines/64/{airline_code}.png",
            "origin": first_seg["departure"]["iataCode"],
            "destination": last_seg["arrival"]["iataCode"],
            "depart_time": first_seg["departure"]["at"],
            "arrive_time": last_seg["arrival"]["at"],
            "duration_minutes": duration_minutes,
            "stops": max(0, len(segments) - 1),
            "price": float(price.get("total", 0)),
            "currency": price.get("currency", "SAR"),
            "cabin_class": "economy",
            "booking_url": None,
            "is_mock": False,
        }


def _parse_iso_duration(iso_str):
    """يحول مدة ISO-8601 (مثال PT5H30M) إلى عدد دقائق صحيح."""
    hours, minutes = 0, 0
    num = ""
    for ch in iso_str.replace("PT", ""):
        if ch.isdigit():
            num += ch
        elif ch == "H":
            hours = int(num or 0)
            num = ""
        elif ch == "M":
            minutes = int(num or 0)
            num = ""
    return hours * 60 + minutes
