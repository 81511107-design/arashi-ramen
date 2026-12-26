"""熱感出單機排版與出單佇列服務（支援未來 ESC/POS Agent 或雲端印表機輪詢）."""

import json
import unicodedata
from app.models import db, Order, PrintJob, to_taipei

PAPER_WIDTH_COLS = 32  # 58mm 熱感紙標準等寬字元寬度（約 16 個中文字）


def _char_width(ch: str) -> int:
    return 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1


def _display_width(text: str) -> int:
    return sum(_char_width(c) for c in text)


def _center(text: str, width: int = PAPER_WIDTH_COLS) -> str:
    pad = max(0, width - _display_width(text))
    left = pad // 2
    return (" " * left) + text


def _lr_line(left: str, right: str, width: int = PAPER_WIDTH_COLS) -> str:
    space = max(1, width - _display_width(left) - _display_width(right))
    return f"{left}{' ' * space}{right}"


def _wrap_text(text: str, width: int = PAPER_WIDTH_COLS, indent: str = "  ") -> list[str]:
    if not text:
        return []
    lines = []
    cur = indent
    cur_w = _display_width(indent)
    for ch in text:
        cw = _char_width(ch)
        if cur_w + cw > width and cur != indent:
            lines.append(cur)
            cur = indent + ch
            cur_w = _display_width(indent) + cw
        else:
            cur += ch
            cur_w += cw
    if cur.strip():
        lines.append(cur)
    return lines


def _wrap_options(options_text: str, width: int = PAPER_WIDTH_COLS, indent: str = "  ") -> list[str]:
    """優先在 ' / ' 分隔點換行，避免把 (+$35) 截成兩行."""
    if not options_text:
        return []
    tokens = [t.strip() for t in options_text.split(" / ") if t.strip()]
    lines: list[str] = []
    cur = indent
    cur_w = _display_width(indent)
    for token in tokens:
        sep = " / " if cur != indent else ""
        addition = sep + token
        add_w = _display_width(addition)
        if cur != indent and cur_w + add_w > width:
            lines.append(cur)
            cur = indent + token
            cur_w = _display_width(cur)
        else:
            cur += addition
            cur_w += add_w
    if cur.strip():
        lines.append(cur)
    return lines


def format_kitchen_ticket(order: Order, app_config: dict) -> str:
    """廚房製作單（強調桌號、單號與客製化細節，不顯示金額）."""
    tz_name = app_config.get("APP_TIMEZONE", "Asia/Taipei")
    local_dt = to_taipei(order.created_at, tz_name)
    time_str = local_dt.strftime("%Y-%m-%d %H:%M:%S") if local_dt else ""
    sep = "-" * PAPER_WIDTH_COLS
    dsep = "=" * PAPER_WIDTH_COLS

    lines = [
        dsep,
        _center("【 廚房製作單 】"),
        _center(app_config.get("RESTAURANT_NAME", "嵐屋拉麵")),
        dsep,
        _lr_line(f"單號：{order.daily_code}", f"桌號：{order.table_code}"),
        f"時間：{time_str}",
        sep,
    ]

    for idx, item in enumerate(order.items, start=1):
        lines.append(_lr_line(f"{idx}. {item.item_name_snapshot}", f"x{item.quantity}"))
        if item.options_text_snapshot:
            lines.extend(_wrap_options(item.options_text_snapshot, indent="   • "))
        if item.item_note:
            lines.extend(_wrap_text(f"備註：{item.item_note}", indent="   "))

    if order.note:
        lines.append(sep)
        lines.extend(_wrap_text(f"整單備註：{order.note}", indent=""))

    lines.extend([dsep, _center("請核對桌號出餐"), ""])
    return "\n".join(lines)


def format_receipt_ticket(order: Order, app_config: dict) -> str:
    """顧客憑單 / 櫃檯結帳單（含獨立單號與金額明細）."""
    tz_name = app_config.get("APP_TIMEZONE", "Asia/Taipei")
    local_dt = to_taipei(order.created_at, tz_name)
    time_str = local_dt.strftime("%Y-%m-%d %H:%M:%S") if local_dt else ""
    sep = "-" * PAPER_WIDTH_COLS
    dsep = "=" * PAPER_WIDTH_COLS

    pay_label = "已付款" if order.payment_status == "paid" else "尚未付款（櫃檯結帳）"

    lines = [
        dsep,
        _center(app_config.get("RESTAURANT_NAME", "嵐屋拉麵")),
        _center(app_config.get("RESTAURANT_SUBTITLE", "ARASHI RAMEN")),
        _center("內用點餐憑單"),
        dsep,
        _lr_line(f"取餐/結帳單號：{order.daily_code}", f"桌號：{order.table_code}"),
        f"日期：{time_str}",
        f"狀態：{pay_label}",
        sep,
    ]

    for item in order.items:
        lines.append(_lr_line(f"{item.item_name_snapshot} x{item.quantity}", f"${item.line_total_twd}"))
        if item.options_text_snapshot:
            lines.extend(_wrap_options(item.options_text_snapshot, indent="  "))
        if item.item_note:
            lines.extend(_wrap_text(f"備註：{item.item_note}", indent="  "))

    lines.extend([
        sep,
        _lr_line("服務費（免收）", "$0"),
        _lr_line("應付總金額", f"NT$ {order.total_twd:,}"),
        dsep,
        _center("請憑本單號至櫃檯結帳"),
        _center(app_config.get("RESTAURANT_PHONE", "")),
        "",
    ])
    return "\n".join(lines)


def build_print_job_payload(order: Order, job_type: str, app_config: dict) -> tuple[str, str]:
    if job_type == "receipt":
        text = format_receipt_ticket(order, app_config)
    else:
        text = format_kitchen_ticket(order, app_config)

    tz_name = app_config.get("APP_TIMEZONE", "Asia/Taipei")
    structured = order.to_dict(tz_name=tz_name)
    structured["job_type"] = job_type
    structured["restaurant_name"] = app_config.get("RESTAURANT_NAME", "嵐屋拉麵")
    return text, json.dumps(structured, ensure_ascii=False)


def enqueue_order_print_jobs(
    order: Order,
    app_config: dict,
    job_types: tuple[str, ...] = ("kitchen", "receipt"),
) -> list[PrintJob]:
    jobs = []
    for job_type in job_types:
        payload_text, payload_json = build_print_job_payload(order, job_type, app_config)
        job = PrintJob(
            order=order,
            job_type=job_type,
            status="pending",
            payload_text=payload_text,
            payload_json=payload_json,
        )
        db.session.add(job)
        jobs.append(job)
    return jobs


def reprint_order(order: Order, app_config: dict, job_type: str = "kitchen") -> PrintJob:
    if job_type not in ("kitchen", "receipt"):
        job_type = "kitchen"
    jobs = enqueue_order_print_jobs(order, app_config, job_types=(job_type,))
    db.session.commit()
    return jobs[0]
