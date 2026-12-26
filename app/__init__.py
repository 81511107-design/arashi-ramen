"""嵐屋拉麵 Flask 應用程式工廠."""

from pathlib import Path
from flask import Flask, jsonify
from app.config import Config
from app.models import db, to_taipei
from app.seed import seed_database


def create_app(config_class: type[Config] = Config) -> Flask:
    app_dir = Path(__file__).resolve().parent
    app = Flask(
        __name__,
        template_folder=str(app_dir / "templates"),
        static_folder=str(app_dir / "static"),
    )
    app.config.from_object(config_class)

    db.init_app(app)

    # 註冊模板常用變數與篩選器
    @app.context_processor
    def inject_restaurant_meta():
        return {
            "restaurant_name": app.config["RESTAURANT_NAME"],
            "restaurant_subtitle": app.config["RESTAURANT_SUBTITLE"],
            "restaurant_address": app.config["RESTAURANT_ADDRESS"],
            "restaurant_phone": app.config["RESTAURANT_PHONE"],
            "restaurant_hours": app.config["RESTAURANT_HOURS"],
            "using_ephemeral_db": app.config.get("USING_EPHEMERAL_DB", False),
            "using_default_admin_password": app.config.get("USING_DEFAULT_ADMIN_PASSWORD", False),
            "using_default_print_token": app.config.get("USING_DEFAULT_PRINT_TOKEN", False),
        }

    @app.template_filter("taipei_time")
    def taipei_time_filter(dt, fmt: str = "%Y-%m-%d %H:%M"):
        local = to_taipei(dt, app.config.get("APP_TIMEZONE", "Asia/Taipei"))
        return local.strftime(fmt) if local else ""

    @app.template_filter("twd")
    def twd_filter(amount):
        try:
            return f"NT$ {int(amount):,}"
        except (TypeError, ValueError):
            return "NT$ 0"

    # 註冊藍圖
    from app.routes.public import public_bp
    from app.routes.admin import admin_bp
    from app.routes.print_api import print_api_bp

    app.register_blueprint(public_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(print_api_bp)

    @app.get("/healthz")
    def healthz():
        return jsonify({
            "status": "ok",
            "db_ephemeral": app.config.get("USING_EPHEMERAL_DB", False),
        })

    # 自動建立資料表並載入範例種子資料（冪等）
    with app.app_context():
        try:
            db.create_all()
            seed_database()
        except Exception as exc:  # pragma: no cover - 記錄但不阻塞啟動診斷
            app.logger.error("Database initialization failed: %s", exc)

    return app
