"""資料庫模型定義（SQLAlchemy ORM）."""

from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()

TAIPEI_TZ = ZoneInfo("Asia/Taipei")


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def to_taipei(dt: datetime | None, tz_name: str = "Asia/Taipei") -> datetime | None:
    if dt is None:
        return None
    tz = ZoneInfo(tz_name)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(tz)


def today_str(tz_name: str = "Asia/Taipei") -> str:
    return datetime.now(ZoneInfo(tz_name)).strftime("%Y-%m-%d")


class MenuCategory(db.Model):
    __tablename__ = "menu_categories"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(64), nullable=False)
    subtitle = db.Column(db.String(64), default="")
    sort_order = db.Column(db.Integer, default=0, nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)

    items = db.relationship(
        "MenuItem",
        back_populates="category",
        order_by="MenuItem.sort_order, MenuItem.id",
        lazy="selectin",
    )


class MenuItem(db.Model):
    __tablename__ = "menu_items"

    id = db.Column(db.Integer, primary_key=True)
    category_id = db.Column(db.Integer, db.ForeignKey("menu_categories.id"), nullable=False, index=True)
    name = db.Column(db.String(100), nullable=False)
    name_en = db.Column(db.String(100), default="")
    description = db.Column(db.String(300), default="")
    price_twd = db.Column(db.Integer, nullable=False)
    image_url = db.Column(db.String(300), default="")
    illustration_key = db.Column(db.String(40), default="ramen")
    tags = db.Column(db.String(120), default="")
    is_sold_out = db.Column(db.Boolean, default=False, nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    sort_order = db.Column(db.Integer, default=0, nullable=False)

    category = db.relationship("MenuCategory", back_populates="items")
    option_groups = db.relationship(
        "OptionGroup",
        back_populates="item",
        order_by="OptionGroup.sort_order, OptionGroup.id",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    def tag_list(self) -> list[str]:
        return [t.strip() for t in (self.tags or "").split(",") if t.strip()]

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "category_id": self.category_id,
            "name": self.name,
            "name_en": self.name_en,
            "description": self.description,
            "price_twd": self.price_twd,
            "image_url": self.image_url,
            "illustration_key": self.illustration_key,
            "tags": self.tag_list(),
            "is_sold_out": self.is_sold_out,
            "option_groups": [g.to_dict() for g in self.option_groups if g.is_active],
        }


class OptionGroup(db.Model):
    __tablename__ = "option_groups"

    id = db.Column(db.Integer, primary_key=True)
    item_id = db.Column(db.Integer, db.ForeignKey("menu_items.id"), nullable=False, index=True)
    name = db.Column(db.String(64), nullable=False)
    select_type = db.Column(db.String(16), default="single", nullable=False)  # single | multi
    is_required = db.Column(db.Boolean, default=False, nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    sort_order = db.Column(db.Integer, default=0, nullable=False)

    item = db.relationship("MenuItem", back_populates="option_groups")
    choices = db.relationship(
        "OptionChoice",
        back_populates="group",
        order_by="OptionChoice.sort_order, OptionChoice.id",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "select_type": self.select_type,
            "is_required": self.is_required,
            "choices": [c.to_dict() for c in self.choices if c.is_active],
        }


class OptionChoice(db.Model):
    __tablename__ = "option_choices"

    id = db.Column(db.Integer, primary_key=True)
    group_id = db.Column(db.Integer, db.ForeignKey("option_groups.id"), nullable=False, index=True)
    name = db.Column(db.String(64), nullable=False)
    extra_price_twd = db.Column(db.Integer, default=0, nullable=False)
    is_default = db.Column(db.Boolean, default=False, nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    sort_order = db.Column(db.Integer, default=0, nullable=False)

    group = db.relationship("OptionGroup", back_populates="choices")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "extra_price_twd": self.extra_price_twd,
            "is_default": self.is_default,
        }


class DiningTable(db.Model):
    __tablename__ = "dining_tables"

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(16), unique=True, nullable=False, index=True)
    label = db.Column(db.String(64), nullable=False)
    zone = db.Column(db.String(32), default="一般席", nullable=False)
    sort_order = db.Column(db.Integer, default=0, nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)


class Order(db.Model):
    __tablename__ = "orders"
    __table_args__ = (
        db.UniqueConstraint("order_date", "daily_code", name="uq_order_date_daily_code"),
        db.UniqueConstraint("order_date", "order_seq", name="uq_order_date_seq"),
    )

    id = db.Column(db.Integer, primary_key=True)
    daily_code = db.Column(db.String(16), nullable=False, index=True)  # e.g. A001
    order_date = db.Column(db.String(10), nullable=False, index=True)  # YYYY-MM-DD (Asia/Taipei)
    order_seq = db.Column(db.Integer, nullable=False)
    lookup_token = db.Column(db.String(32), nullable=False, index=True)

    table_code = db.Column(db.String(16), nullable=False, index=True)
    table_label = db.Column(db.String(64), default="")
    total_twd = db.Column(db.Integer, nullable=False)

    order_status = db.Column(db.String(20), default="new", nullable=False, index=True)
    # new | preparing | completed | cancelled
    payment_status = db.Column(db.String(20), default="unpaid", nullable=False, index=True)
    # unpaid | paid | refunded
    payment_method = db.Column(db.String(20), default="counter", nullable=False)
    # counter | ecpay | linepay (第二階段金流預留)
    external_trade_no = db.Column(db.String(64), default="", nullable=False)

    idempotency_key = db.Column(db.String(64), unique=True, nullable=False, index=True)
    note = db.Column(db.String(300), default="")

    created_at = db.Column(db.DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    items = db.relationship(
        "OrderItem",
        back_populates="order",
        order_by="OrderItem.id",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    print_jobs = db.relationship(
        "PrintJob",
        back_populates="order",
        order_by="PrintJob.id.desc()",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    def to_dict(self, tz_name: str = "Asia/Taipei", include_print_jobs: bool = False) -> dict:
        local_dt = to_taipei(self.created_at, tz_name)
        data = {
            "id": self.id,
            "daily_code": self.daily_code,
            "order_date": self.order_date,
            "table_code": self.table_code,
            "table_label": self.table_label,
            "total_twd": self.total_twd,
            "order_status": self.order_status,
            "payment_status": self.payment_status,
            "payment_method": self.payment_method,
            "note": self.note,
            "created_at": local_dt.isoformat() if local_dt else None,
            "created_time_display": local_dt.strftime("%H:%M") if local_dt else "",
            "created_full_display": local_dt.strftime("%Y-%m-%d %H:%M:%S") if local_dt else "",
            "items": [item.to_dict() for item in self.items],
        }
        if include_print_jobs:
            data["print_jobs"] = [job.to_dict(tz_name) for job in self.print_jobs]
        return data


class OrderItem(db.Model):
    __tablename__ = "order_items"

    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("orders.id"), nullable=False, index=True)
    menu_item_id = db.Column(db.Integer, nullable=False)
    item_name_snapshot = db.Column(db.String(100), nullable=False)
    unit_price_snapshot = db.Column(db.Integer, nullable=False)
    extra_price_snapshot = db.Column(db.Integer, default=0, nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    options_json_snapshot = db.Column(db.Text, default="[]", nullable=False)
    options_text_snapshot = db.Column(db.String(300), default="", nullable=False)
    line_total_twd = db.Column(db.Integer, nullable=False)
    item_note = db.Column(db.String(200), default="")

    order = db.relationship("Order", back_populates="items")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "menu_item_id": self.menu_item_id,
            "name": self.item_name_snapshot,
            "unit_price_twd": self.unit_price_snapshot,
            "extra_price_twd": self.extra_price_snapshot,
            "quantity": self.quantity,
            "options_text": self.options_text_snapshot,
            "line_total_twd": self.line_total_twd,
            "item_note": self.item_note,
        }


class PrintJob(db.Model):
    __tablename__ = "print_jobs"

    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("orders.id"), nullable=False, index=True)
    job_type = db.Column(db.String(20), default="kitchen", nullable=False)  # kitchen | receipt
    status = db.Column(db.String(20), default="pending", nullable=False, index=True)
    # pending | printed | failed
    payload_text = db.Column(db.Text, nullable=False)
    payload_json = db.Column(db.Text, default="{}", nullable=False)
    attempts = db.Column(db.Integer, default=0, nullable=False)
    last_error = db.Column(db.String(300), default="")
    created_at = db.Column(db.DateTime(timezone=True), default=utc_now, nullable=False)
    printed_at = db.Column(db.DateTime(timezone=True), nullable=True)

    order = db.relationship("Order", back_populates="print_jobs")

    def to_dict(self, tz_name: str = "Asia/Taipei") -> dict:
        created_local = to_taipei(self.created_at, tz_name)
        printed_local = to_taipei(self.printed_at, tz_name)
        return {
            "id": self.id,
            "order_id": self.order_id,
            "daily_code": self.order.daily_code if self.order else "",
            "table_code": self.order.table_code if self.order else "",
            "job_type": self.job_type,
            "status": self.status,
            "payload_text": self.payload_text,
            "attempts": self.attempts,
            "last_error": self.last_error,
            "created_at": created_local.strftime("%Y-%m-%d %H:%M:%S") if created_local else "",
            "printed_at": printed_local.strftime("%Y-%m-%d %H:%M:%S") if printed_local else "",
        }
