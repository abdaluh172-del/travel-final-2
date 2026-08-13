"""
FlightAPI.io Flight Provider (بيانات حقيقية)
===============================================
بديل عن Amadeus بعد إغلاق منصة Amadeus Self-Service بالكامل في
17 يوليو 2026 (توقف التسجيل قبلها، وأصبحت الآن Enterprise فقط).

يستخدم Oneway Trip API من https://www.flightapi.io (تحقق من التوثيق
الفعلي بتاريخ الكتابة - Skyscanner-sourced data، استجابة مرجعية
itineraries/legs/segments/places/carriers).

خطة مجانية: 100 طلب / 30 يومًا (كل بحث = 2 نقطة رصيد).

**قيد معروف**: التوثيق المتاح يغطي بثقة الرحلات ذات الاتجاه الواحد
(Oneway Trip API) فقط. لم يتم التحقق من مخطط Round Trip API بنفس
الدقة، لذا عند وجود return_date نرجع تلقائيًا لبيانات Mock بدل تخمين
تنسيق طلب قد يكون خاطئًا. حدّث هذا الملف إن توفر توثيق Round Trip
موثّق بنفس الطريقة.
"""
import requests

from providers.base import FlightProvider
from providers.mock_provider import MockFlightProvider, AIRLINES

_AIRLINE_NAME_BY_CODE = {a["code"]: (a["name"], a["name_ar"]) for a in AIRLINES}

BASE_URL = "https://api.flightapi.io/onewaytrip"

_CABIN_MAP = {
    "economy": "Economy",
    "premium_economy": "Premium_Economy",
    "business": "Business",
    "first": "First",
}


class FlightAPIProvider(FlightProvider):
    key = "flightapi"
    is_mock = False

    def __init__(self, api_key):
        self.api_key = api_key
        self._fallback = MockFlightProvider()

    def search(self, origin, destination, depart_date, return_date=None,
               passengers=1, cabin_class="economy"):
        try:
            if return_date:
                # لم يُتحقق من مخطط Round Trip API بثقة كافية - رجوع آمن لتفادي طلب مكسور
                return self._fallback.search(origin, destination, depart_date, return_date, passengers, cabin_class)
            return self._search_oneway(origin, destination, depart_date, passengers, cabin_class)
        except Exception:
            return self._fallback.search(origin, destination, depart_date, return_date, passengers, cabin_class)

    def _search_oneway(self, origin, destination, depart_date, passengers, cabin_class):
        origin = (origin or "").upper().strip()
        destination = (destination or "").upper().strip()
        cabin = _CABIN_MAP.get(cabin_class, "Economy")

        url = (
            f"{BASE_URL}/{self.api_key}/{origin}/{destination}/{depart_date}"
            f"/{max(1, int(passengers or 1))}/0/0/{cabin}/SAR"
        )
        resp = requests.get(url, timeout=20)
        resp.raise_for_status()
        data = resp.json()

        places = {p.get("id"): p for p in data.get("places", [])}
        carriers = {c.get("id"): c for c in data.get("carriers", [])}
        legs_by_id = {leg.get("id"): leg for leg in data.get("legs", [])}

        results = []
        for itinerary in data.get("itineraries", []):
            try:
                flight = self._transform_itinerary(itinerary, legs_by_id, places, carriers, origin, destination)
                if flight:
                    results.append(flight)
            except Exception:
                continue  # تجاهل عنصر واحد مشوّه بدل إسقاط كل النتائج
        return results

    def _transform_itinerary(self, itinerary, legs_by_id, places, carriers, origin, destination):
        leg_ids = itinerary.get("leg_ids") or []
        if not leg_ids:
            return None
        leg = legs_by_id.get(leg_ids[0])
        if not leg:
            return None

        pricing_options = itinerary.get("pricing_options") or []
        if not pricing_options:
            return None
        best_price = min(pricing_options, key=lambda po: po.get("price", {}).get("amount", float("inf")))
        price_amount = best_price.get("price", {}).get("amount", 0)

        carrier_ids = leg.get("marketing_carrier_ids") or []
        carrier = carriers.get(carrier_ids[0]) if carrier_ids else {}
        airline_code = (carrier.get("iata") or carrier.get("iata_code") or carrier.get("code") or "").upper()
        airline_name = carrier.get("name") or airline_code or "غير معروف"
        airline_name_ar = _AIRLINE_NAME_BY_CODE.get(airline_code, (airline_name, airline_name))[1]

        origin_place = places.get(leg.get("origin_place_id"), {})
        dest_place = places.get(leg.get("destination_place_id"), {})
        origin_code = origin_place.get("iata") or origin_place.get("iata_code") or origin
        dest_code = dest_place.get("iata") or dest_place.get("iata_code") or destination

        return {
            "id": itinerary.get("id", ""),
            "provider": self.key,
            "airline_code": airline_code or "??",
            "airline_name": airline_name,
            "airline_name_ar": airline_name_ar,
            "logo_url": f"https://images.kiwi.com/airlines/64/{airline_code}.png" if airline_code else None,
            "origin": origin_code,
            "destination": dest_code,
            "depart_time": leg.get("departure"),
            "arrive_time": leg.get("arrival"),
            "duration_minutes": leg.get("duration", 0),
            "stops": max(0, leg.get("stop_count", 0)),
            "price": float(price_amount),
            "currency": "SAR",
            "cabin_class": "economy",
            "booking_url": None,
            "is_mock": False,
        }
