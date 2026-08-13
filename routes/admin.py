from flask import Blueprint, jsonify, session, current_app, request

from extensions import db
from models import User, Airline, SearchLog, TripPlan, Destination
from providers.registry import PROVIDERS

admin_bp = Blueprint("admin", __name__)


def _require_admin():
    user_id = session.get("user_id")
    if not user_id:
        return False
    user = User.query.get(user_id)
    return bool(user and user.is_admin)


@admin_bp.route("/api/admin/stats", methods=["GET"])
def admin_stats():
    if not _require_admin():
        return jsonify({"error": "غير مصرح لك بالوصول"}), 403

    return jsonify({
        "users_count": User.query.count(),
        "airlines_count": Airline.query.count(),
        "destinations_count": Destination.query.count(),
        "searches_count": SearchLog.query.count(),
        "trip_plans_count": TripPlan.query.count(),
    })


@admin_bp.route("/api/admin/searches", methods=["GET"])
def admin_searches():
    if not _require_admin():
        return jsonify({"error": "غير مصرح لك بالوصول"}), 403
    logs = SearchLog.query.order_by(SearchLog.created_at.desc()).limit(100).all()
    return jsonify([l.to_dict() for l in logs])


@admin_bp.route("/api/admin/airlines", methods=["GET"])
def admin_airlines():
    if not _require_admin():
        return jsonify({"error": "غير مصرح لك بالوصول"}), 403
    airlines = Airline.query.all()
    return jsonify([a.to_dict() for a in airlines])


@admin_bp.route("/api/admin/users", methods=["GET"])
def admin_users():
    if not _require_admin():
        return jsonify({"error": "غير مصرح لك بالوصول"}), 403
    users = User.query.order_by(User.created_at.desc()).limit(200).all()
    return jsonify([u.to_dict() for u in users])


@admin_bp.route("/api/admin/providers-status", methods=["GET"])
def admin_providers_status():
    if not _require_admin():
        return jsonify({"error": "غير مصرح لك بالوصول"}), 403
    return jsonify({
        "flight_providers": [{"key": k, "is_mock": v.is_mock} for k, v in PROVIDERS.items()],
        "active_flight_provider": current_app.config.get("FLIGHT_PROVIDER", "mock"),
        "ai_provider": current_app.config.get("AI_PROVIDER", "mock"),
        "ai_key_configured": bool(current_app.config.get("ANTHROPIC_API_KEY")),
        "amadeus_configured": bool(current_app.config.get("AMADEUS_CLIENT_ID") and current_app.config.get("AMADEUS_CLIENT_SECRET")),
        "flightapi_configured": bool(current_app.config.get("FLIGHTAPI_KEY")),
    })


@admin_bp.route("/api/admin/users/<int:user_id>/toggle-admin", methods=["POST"])
def toggle_admin(user_id):
    """يسمح لأي إداري حالي بترقية أو تنزيل صلاحية إداري لمستخدم آخر.
    هذا يزيل الاعتماد على حساب admin@travel-ai.local الثابت بالكود
    كمصدر وحيد للصلاحيات الإدارية."""
    if not _require_admin():
        return jsonify({"error": "غير مصرح لك بالوصول"}), 403

    acting_user_id = session.get("user_id")
    if user_id == acting_user_id:
        return jsonify({"error": "لا يمكنك تغيير صلاحيتك الخاصة"}), 400

    target = User.query.get(user_id)
    if not target:
        return jsonify({"error": "المستخدم غير موجود"}), 404

    target.is_admin = not target.is_admin
    db.session.commit()
    return jsonify({"user": target.to_dict()})
