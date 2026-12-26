"""前台掃碼點餐頁面與公開 API."""

import hmac
from flask import (
    Blueprint,
    current_app,
    jsonify,
    render_template,
    request,
    url_for,
)
from app.models import DiningTable, MenuCategory, Order, today_str
from app.services.order_service import OrderValidationError, create_order

public_bp = Blueprint("public", __name__)


def _serialize_menu() -> list[dict]:
    categories = (
        MenuCategory.query.filter_by(is_active=True)
        .order_by(MenuCategory.sort_order, MenuCategory.id)
        .all()
    )
    result = []
    for cat in categories:
        active_items = [item.to_dict() for item in cat.items if item.is_active]
        if active_items:
            result.append({
                "id": cat.id,
                "name": cat.name,
                "subtitle": cat.subtitle,
                "items": active_items,
            })
    return result


@public_bp.get("/")
def menu_page():
    raw_table = (request.args.get("table") or "").strip().upper()
    tables = (
        DiningTable.query.filter_by(is_active=True)
        .order_by(DiningTable.sort_order, DiningTable.id)
        .all()
    )
    table_map = {t.code: t for t in tables}

    active_table = table_map.get(raw_table) if raw_table else None
    table_error = ""
    if raw_table and not active_table:
        table_error = f"找不到桌號「{raw_table}」，請重新確認或選擇以下座位。"

    categories = _serialize_menu()
    return render_template(
        "menu.html",
        categories=categories,
        tables=tables,
        active_table=active_table,
        table_error=table_error,
    )


@public_bp.get("/api/menu")
def api_menu():
    return jsonify({"categories": _serialize_menu()})


@public_bp.post("/api/orders")
def api_create_order():
    payload = request.get_json(silent=True)
    if payload is None:
        return jsonify({"error": "請求內容必須為 JSON 格式"}), 400

    try:
        order, created = create_order(payload, current_app.config)
    except OrderValidationError as exc:
        return jsonify({"error": exc.message}), exc.status_code

    tz_name = current_app.config.get("APP_TIMEZONE", "Asia/Taipei")
    redirect_url = url_for(
        "public.order_receipt_page",
        daily_code=order.daily_code,
        k=order.lookup_token,
        date=order.order_date,
    )
    return jsonify({
        "created": created,
        "order": order.to_dict(tz_name=tz_name),
        "redirect_url": redirect_url,
    }), (201 if created else 200)


def _find_verified_order(daily_code: str) -> Order | None:
    token = (request.args.get("k") or "").strip()
    if not token:
        return None
    tz_name = current_app.config.get("APP_TIMEZONE", "Asia/Taipei")
    order_date = (request.args.get("date") or today_str(tz_name)).strip()

    order = Order.query.filter_by(order_date=order_date, daily_code=daily_code.upper()).first()
    if not order:
        return None
    if not hmac.compare_digest(order.lookup_token, token):
        return None
    return order


@public_bp.get("/order/<daily_code>")
def order_receipt_page(daily_code: str):
    order = _find_verified_order(daily_code)
    if not order:
        return render_template("order_not_found.html", daily_code=daily_code.upper()), 404
    return render_template("order_success.html", order=order)


@public_bp.get("/api/order/<daily_code>/status")
def api_order_status(daily_code: str):
    order = _find_verified_order(daily_code)
    if not order:
        return jsonify({"error": "找不到訂單或驗證碼無效"}), 404
    return jsonify({
        "daily_code": order.daily_code,
        "order_status": order.order_status,
        "payment_status": order.payment_status,
        "total_twd": order.total_twd,
    })
