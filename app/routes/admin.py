"""店家後台（訂單看板、模擬出單機、售完開關、桌號 QR Code 產生器）."""

import hmac
import secrets
from functools import wraps
from flask import (
    Blueprint,
    Response,
    current_app,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from app.models import (
    db,
    DiningTable,
    MenuCategory,
    MenuItem,
    Order,
    PrintJob,
    today_str,
    utc_now,
)
from app.services.order_service import create_order
from app.services.print_service import reprint_order
from app.services.qr_service import generate_table_qr_png

admin_bp = Blueprint("admin", __name__)

ALLOWED_ORDER_STATUSES = {"new", "preparing", "completed", "cancelled"}
ALLOWED_PAYMENT_STATUSES = {"unpaid", "paid", "refunded"}
ALLOWED_PRINT_STATUSES = {"pending", "printed", "failed"}


def admin_required_page(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("is_admin"):
            return redirect(url_for("admin.login_page", next=request.path))
        return fn(*args, **kwargs)
    return wrapper


def admin_required_api(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("is_admin"):
            return jsonify({"error": "請先登入店家後台"}), 401
        return fn(*args, **kwargs)
    return wrapper


def _get_base_url() -> str:
    configured = (current_app.config.get("PUBLIC_BASE_URL") or "").strip().rstrip("/")
    if configured:
        return configured
    return request.url_root.rstrip("/")


@admin_bp.get("/admin")
def admin_index():
    if session.get("is_admin"):
        return redirect(url_for("admin.orders_page"))
    return redirect(url_for("admin.login_page"))


@admin_bp.route("/admin/login", methods=["GET", "POST"])
def login_page():
    if request.method == "POST":
        password = request.form.get("password") or ""
        expected = current_app.config.get("ADMIN_PASSWORD", "")
        if expected and hmac.compare_digest(password, expected):
            session["is_admin"] = True
            next_url = request.args.get("next") or ""
            if next_url.startswith("/admin"):
                return redirect(next_url)
            return redirect(url_for("admin.orders_page"))
        flash("密碼錯誤，請重新輸入。", "error")

    return render_template("admin/login.html")


@admin_bp.post("/admin/logout")
def logout():
    session.pop("is_admin", None)
    return redirect(url_for("admin.login_page"))


@admin_bp.get("/admin/orders")
@admin_required_page
def orders_page():
    tz_name = current_app.config.get("APP_TIMEZONE", "Asia/Taipei")
    selected_date = (request.args.get("date") or today_str(tz_name)).strip()
    return render_template("admin/orders.html", selected_date=selected_date, active_nav="orders")


@admin_bp.get("/admin/print-queue")
@admin_required_page
def print_queue_page():
    return render_template("admin/print_queue.html", active_nav="print_queue")


@admin_bp.get("/admin/menu")
@admin_required_page
def menu_manage_page():
    categories = (
        MenuCategory.query.order_by(MenuCategory.sort_order, MenuCategory.id).all()
    )
    return render_template("admin/menu.html", categories=categories, active_nav="menu")


@admin_bp.get("/admin/qr")
@admin_required_page
def qr_page():
    tables = (
        DiningTable.query.filter_by(is_active=True)
        .order_by(DiningTable.sort_order, DiningTable.id)
        .all()
    )
    base_url = _get_base_url()
    table_cards = [
        {
            "code": t.code,
            "label": t.label,
            "zone": t.zone,
            "order_url": f"{base_url}/?table={t.code}",
            "qr_url": url_for("admin.qr_png", table_code=t.code),
            "download_url": url_for("admin.qr_png", table_code=t.code, download=1),
        }
        for t in tables
    ]
    return render_template(
        "admin/qr.html",
        table_cards=table_cards,
        base_url=base_url,
        active_nav="qr",
    )


@admin_bp.get("/admin/qr/<table_code>.png")
@admin_required_page
def qr_png(table_code: str):
    code = table_code.strip().upper()
    table = DiningTable.query.filter_by(code=code, is_active=True).first()
    if not table:
        return "Table not found", 404

    base_url = _get_base_url()
    target_url = f"{base_url}/?table={table.code}"
    png_bytes = generate_table_qr_png(target_url)

    headers = {"Cache-Control": "no-store"}
    if request.args.get("download") == "1":
        headers["Content-Disposition"] = f'attachment; filename="arashi-table-{table.code}.png"'
    return Response(png_bytes, mimetype="image/png", headers=headers)


# ===== Admin JSON API =====

@admin_bp.get("/api/admin/orders")
@admin_required_api
def api_admin_orders():
    tz_name = current_app.config.get("APP_TIMEZONE", "Asia/Taipei")
    selected_date = (request.args.get("date") or today_str(tz_name)).strip()

    orders = (
        Order.query.filter_by(order_date=selected_date)
        .order_by(Order.id.desc())
        .all()
    )
    pending_print_count = PrintJob.query.filter_by(status="pending").count()

    valid_orders = [o for o in orders if o.order_status != "cancelled"]
    summary = {
        "total_orders": len(valid_orders),
        "new_count": sum(1 for o in valid_orders if o.order_status == "new"),
        "preparing_count": sum(1 for o in valid_orders if o.order_status == "preparing"),
        "unpaid_count": sum(1 for o in valid_orders if o.payment_status == "unpaid"),
        "revenue_twd": sum(o.total_twd for o in valid_orders),
        "paid_revenue_twd": sum(o.total_twd for o in valid_orders if o.payment_status == "paid"),
        "pending_print_count": pending_print_count,
    }

    return jsonify({
        "date": selected_date,
        "summary": summary,
        "orders": [o.to_dict(tz_name=tz_name, include_print_jobs=True) for o in orders],
    })


@admin_bp.patch("/api/admin/orders/<int:order_id>")
@admin_required_api
def api_admin_update_order(order_id: int):
    order = db.session.get(Order, order_id)
    if not order:
        return jsonify({"error": "找不到該筆訂單"}), 404

    data = request.get_json(silent=True) or {}
    if "order_status" in data:
        new_status = str(data["order_status"]).strip()
        if new_status not in ALLOWED_ORDER_STATUSES:
            return jsonify({"error": "無效的訂單狀態"}), 400
        order.order_status = new_status

    if "payment_status" in data:
        new_pay = str(data["payment_status"]).strip()
        if new_pay not in ALLOWED_PAYMENT_STATUSES:
            return jsonify({"error": "無效的付款狀態"}), 400
        order.payment_status = new_pay

    db.session.commit()
    tz_name = current_app.config.get("APP_TIMEZONE", "Asia/Taipei")
    return jsonify({"order": order.to_dict(tz_name=tz_name, include_print_jobs=True)})


@admin_bp.post("/api/admin/orders/<int:order_id>/reprint")
@admin_required_api
def api_admin_reprint_order(order_id: int):
    order = db.session.get(Order, order_id)
    if not order:
        return jsonify({"error": "找不到該筆訂單"}), 404

    data = request.get_json(silent=True) or {}
    job_type = str(data.get("job_type", "kitchen")).strip()
    job = reprint_order(order, current_app.config, job_type=job_type)
    tz_name = current_app.config.get("APP_TIMEZONE", "Asia/Taipei")
    return jsonify({"print_job": job.to_dict(tz_name=tz_name)}), 201


@admin_bp.post("/api/admin/demo-order")
@admin_required_api
def api_admin_demo_order():
    """一鍵建立測試訂單，方便驗證看板與模擬出單機."""
    table = DiningTable.query.filter_by(is_active=True).order_by(DiningTable.sort_order).first()
    ramen = MenuItem.query.filter_by(is_active=True, is_sold_out=False).order_by(MenuItem.id).first()
    side = MenuItem.query.filter(MenuItem.is_active.is_(True), MenuItem.is_sold_out.is_(False), MenuItem.id != ramen.id).first()

    if not table or not ramen:
        return jsonify({"error": "找不到可用桌號或餐點"}), 400

    items_payload = []
    # 自動選預設必選選項
    ramen_choices = []
    for grp in ramen.option_groups:
        if grp.is_active and grp.is_required:
            default_choice = next((c for c in grp.choices if c.is_active and c.is_default), None)
            if not default_choice:
                default_choice = next((c for c in grp.choices if c.is_active), None)
            if default_choice:
                ramen_choices.append(default_choice.id)
    # 若有加溏心蛋選項就順手勾起來示範加價客製
    for grp in ramen.option_groups:
        if grp.select_type == "multi":
            egg = next((c for c in grp.choices if "溏心蛋" in c.name and c.is_active), None)
            if egg:
                ramen_choices.append(egg.id)

    items_payload.append({
        "item_id": ramen.id,
        "quantity": 1,
        "option_choice_ids": ramen_choices,
        "item_note": "湯要熱一點（測試單）",
    })

    if side:
        side_choices = []
        for grp in side.option_groups:
            if grp.is_active and grp.is_required:
                default_choice = next((c for c in grp.choices if c.is_active and c.is_default), None)
                if not default_choice:
                    default_choice = next((c for c in grp.choices if c.is_active), None)
                if default_choice:
                    side_choices.append(default_choice.id)
        items_payload.append({
            "item_id": side.id,
            "quantity": 1,
            "option_choice_ids": side_choices,
        })

    order, _ = create_order(
        {
            "table_code": table.code,
            "idempotency_key": f"demo-{secrets.token_hex(8)}",
            "note": "此筆為後台測試訂單",
            "items": items_payload,
        },
        current_app.config,
    )
    tz_name = current_app.config.get("APP_TIMEZONE", "Asia/Taipei")
    return jsonify({"order": order.to_dict(tz_name=tz_name, include_print_jobs=True)}), 201


@admin_bp.get("/api/admin/print-jobs")
@admin_required_api
def api_admin_print_jobs():
    status_filter = (request.args.get("status") or "").strip()
    query = PrintJob.query
    if status_filter in ALLOWED_PRINT_STATUSES:
        query = query.filter_by(status=status_filter)

    jobs = query.order_by(PrintJob.id.desc()).limit(60).all()
    tz_name = current_app.config.get("APP_TIMEZONE", "Asia/Taipei")
    counts = {
        "pending": PrintJob.query.filter_by(status="pending").count(),
        "printed": PrintJob.query.filter_by(status="printed").count(),
        "failed": PrintJob.query.filter_by(status="failed").count(),
    }
    return jsonify({
        "counts": counts,
        "jobs": [j.to_dict(tz_name=tz_name) for j in jobs],
    })


@admin_bp.post("/api/admin/print-jobs/<int:job_id>/status")
@admin_required_api
def api_admin_update_print_job(job_id: int):
    job = db.session.get(PrintJob, job_id)
    if not job:
        return jsonify({"error": "找不到列印任務"}), 404

    data = request.get_json(silent=True) or {}
    new_status = str(data.get("status", "")).strip()
    if new_status not in ALLOWED_PRINT_STATUSES:
        return jsonify({"error": "無效的任務狀態"}), 400

    job.status = new_status
    if new_status == "printed":
        job.attempts += 1
        job.printed_at = utc_now()
        job.last_error = ""
    elif new_status == "failed":
        job.attempts += 1
        job.last_error = str(data.get("error", "模擬出單失敗（缺紙或離線）"))[:300]
    else:
        job.last_error = ""

    db.session.commit()
    tz_name = current_app.config.get("APP_TIMEZONE", "Asia/Taipei")
    return jsonify({"job": job.to_dict(tz_name=tz_name)})


@admin_bp.patch("/api/admin/menu-items/<int:item_id>/sold-out")
@admin_required_api
def api_admin_toggle_sold_out(item_id: int):
    item = db.session.get(MenuItem, item_id)
    if not item:
        return jsonify({"error": "找不到餐點"}), 404

    data = request.get_json(silent=True) or {}
    if "is_sold_out" in data:
        item.is_sold_out = bool(data["is_sold_out"])
    else:
        item.is_sold_out = not item.is_sold_out

    db.session.commit()
    return jsonify({"id": item.id, "is_sold_out": item.is_sold_out})
