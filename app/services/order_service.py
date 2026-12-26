"""訂單建立、金額重算、防重複送單與當日流水單號服務."""

import json
import secrets
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from app.models import (
    db,
    DiningTable,
    MenuItem,
    Order,
    OrderItem,
    today_str,
)
from app.services.print_service import enqueue_order_print_jobs


class OrderValidationError(Exception):
    """訂單驗證錯誤（回傳給前端顯示用）."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _format_daily_code(seq: int) -> str:
    """1 -> A001, 999 -> A999, 1000 -> B001."""
    letter_idx = (seq - 1) // 999
    num = ((seq - 1) % 999) + 1
    letter = chr(ord("A") + (letter_idx % 26))
    return f"{letter}{num:03d}"


def _clean_text(value, max_len: int) -> str:
    if value is None:
        return ""
    return str(value).strip()[:max_len]


def create_order(payload: dict, app_config: dict) -> tuple[Order, bool]:
    """建立訂單並寫入出單佇列.

    回傳 (order, created_new)：
    - 若 idempotency_key 已存在，回傳原訂單與 False（避免連點重複出單）
    - 所有金額皆由後端重新查詢資料庫計算，絕不信任前端傳入的價格
    """
    if not isinstance(payload, dict):
        raise OrderValidationError("訂單資料格式錯誤")

    idempotency_key = _clean_text(payload.get("idempotency_key"), 64)
    if len(idempotency_key) < 8:
        idempotency_key = secrets.token_hex(16)

    # 先檢查是否重複送單
    existing = Order.query.filter_by(idempotency_key=idempotency_key).first()
    if existing:
        return existing, False

    table_code = _clean_text(payload.get("table_code"), 16).upper()
    if not table_code:
        raise OrderValidationError("缺少桌號資訊，請重新掃描桌上 QR Code")

    table = DiningTable.query.filter_by(code=table_code, is_active=True).first()
    if not table:
        raise OrderValidationError(f"無效或未啟用的桌號：{table_code}")

    raw_items = payload.get("items")
    if not isinstance(raw_items, list) or len(raw_items) == 0:
        raise OrderValidationError("購物車是空的，請先選擇餐點")
    if len(raw_items) > 40:
        raise OrderValidationError("單筆訂單品項數量過多，請分批送出")

    order_note = _clean_text(payload.get("note"), 300)

    # 逐項驗證並由後端重新計算金額
    prepared_items: list[dict] = []
    grand_total = 0

    for entry in raw_items:
        if not isinstance(entry, dict):
            raise OrderValidationError("餐點項目格式錯誤")

        try:
            menu_item_id = int(entry.get("item_id"))
            quantity = int(entry.get("quantity", 1))
        except (TypeError, ValueError):
            raise OrderValidationError("餐點編號或數量格式錯誤")

        if quantity < 1 or quantity > 20:
            raise OrderValidationError("單品數量必須介於 1 到 20 之間")

        menu_item = MenuItem.query.filter_by(id=menu_item_id, is_active=True).first()
        if not menu_item:
            raise OrderValidationError("購物車內包含已下架的餐點，請重新整理菜單")
        if menu_item.is_sold_out:
            raise OrderValidationError(f"「{menu_item.name}」目前已售完，請移除後再送單")

        raw_choice_ids = entry.get("option_choice_ids") or []
        if not isinstance(raw_choice_ids, list):
            raise OrderValidationError("客製化選項格式錯誤")

        try:
            selected_ids = {int(cid) for cid in raw_choice_ids}
        except (TypeError, ValueError):
            raise OrderValidationError("客製化選項編號無效")

        active_groups = [g for g in menu_item.option_groups if g.is_active]
        valid_choice_ids = set()
        selected_options: list[dict] = []
        extra_per_unit = 0

        for group in active_groups:
            group_choices = {c.id: c for c in group.choices if c.is_active}
            valid_choice_ids.update(group_choices.keys())
            chosen = [group_choices[cid] for cid in group_choices if cid in selected_ids]

            if group.is_required and len(chosen) == 0:
                raise OrderValidationError(f"「{menu_item.name}」尚未選擇必填項目：{group.name}")
            if group.select_type == "single" and len(chosen) > 1:
                raise OrderValidationError(f"「{menu_item.name}」的「{group.name}」只能單選")

            for choice in chosen:
                extra_per_unit += choice.extra_price_twd
                selected_options.append({
                    "group": group.name,
                    "name": choice.name,
                    "extra_price_twd": choice.extra_price_twd,
                })

        if not selected_ids.issubset(valid_choice_ids):
            raise OrderValidationError(f"「{menu_item.name}」包含無效或已停用的客製化選項")

        options_parts = []
        for opt in selected_options:
            if opt["extra_price_twd"] > 0:
                options_parts.append(f"{opt['name']}(+${opt['extra_price_twd']})")
            else:
                options_parts.append(opt["name"])

        line_total = (menu_item.price_twd + extra_per_unit) * quantity
        grand_total += line_total

        prepared_items.append({
            "menu_item_id": menu_item.id,
            "item_name_snapshot": menu_item.name,
            "unit_price_snapshot": menu_item.price_twd,
            "extra_price_snapshot": extra_per_unit,
            "quantity": quantity,
            "options_json_snapshot": json.dumps(selected_options, ensure_ascii=False),
            "options_text_snapshot": " / ".join(options_parts),
            "line_total_twd": line_total,
            "item_note": _clean_text(entry.get("item_note"), 200),
        })

    tz_name = app_config.get("APP_TIMEZONE", "Asia/Taipei")
    order_date = today_str(tz_name)

    # 配發當日流水號（遇併發衝突自動重試）
    for _ in range(5):
        max_seq = (
            db.session.query(func.max(Order.order_seq))
            .filter(Order.order_date == order_date)
            .scalar()
        )
        next_seq = (max_seq or 0) + 1
        daily_code = _format_daily_code(next_seq)

        order = Order(
            daily_code=daily_code,
            order_date=order_date,
            order_seq=next_seq,
            lookup_token=secrets.token_urlsafe(12),
            table_code=table.code,
            table_label=table.label,
            total_twd=grand_total,
            order_status="new",
            payment_status="unpaid",
            payment_method="counter",
            idempotency_key=idempotency_key,
            note=order_note,
        )
        db.session.add(order)

        for item_data in prepared_items:
            db.session.add(OrderItem(order=order, **item_data))

        try:
            db.session.flush()
            enqueue_order_print_jobs(order, app_config, job_types=("kitchen", "receipt"))
            db.session.commit()
            return order, True
        except IntegrityError:
            db.session.rollback()
            # 可能是同一個 idempotency_key 同時送出
            existing = Order.query.filter_by(idempotency_key=idempotency_key).first()
            if existing:
                return existing, False

    raise OrderValidationError("系統忙碌中，請稍候再試一次", status_code=503)
