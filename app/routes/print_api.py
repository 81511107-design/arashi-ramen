"""給未來店內 Python ESC/POS Agent 或雲端印表機輪詢的標準 API.

驗證方式：HTTP Header 需帶 `Authorization: Bearer <PRINT_AGENT_TOKEN>`
"""

import hmac
import json
from functools import wraps
from flask import Blueprint, current_app, jsonify, request
from app.models import db, PrintJob, utc_now

print_api_bp = Blueprint("print_api", __name__, url_prefix="/api/print-jobs")


def require_print_token(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        auth = (request.headers.get("Authorization") or "").strip()
        expected = current_app.config.get("PRINT_AGENT_TOKEN", "")
        if not auth.startswith("Bearer ") or not expected:
            return jsonify({"error": "Missing or invalid Bearer token"}), 401
        provided = auth.removeprefix("Bearer ").strip()
        if not hmac.compare_digest(provided, expected):
            return jsonify({"error": "Unauthorized"}), 401
        return fn(*args, **kwargs)
    return wrapper


@print_api_bp.get("/pending")
@require_print_token
def list_pending_jobs():
    try:
        limit = min(max(int(request.args.get("limit", 10)), 1), 50)
    except (TypeError, ValueError):
        limit = 10

    jobs = (
        PrintJob.query.filter_by(status="pending")
        .order_by(PrintJob.id.asc())
        .limit(limit)
        .all()
    )
    tz_name = current_app.config.get("APP_TIMEZONE", "Asia/Taipei")

    result = []
    for job in jobs:
        item = job.to_dict(tz_name=tz_name)
        try:
            item["payload"] = json.loads(job.payload_json or "{}")
        except json.JSONDecodeError:
            item["payload"] = {}
        result.append(item)

    return jsonify({"count": len(result), "jobs": result})


@print_api_bp.post("/<int:job_id>/ack")
@require_print_token
def ack_job(job_id: int):
    job = db.session.get(PrintJob, job_id)
    if not job:
        return jsonify({"error": "Print job not found"}), 404

    job.status = "printed"
    job.attempts += 1
    job.printed_at = utc_now()
    job.last_error = ""
    db.session.commit()
    return jsonify({"id": job.id, "status": job.status})


@print_api_bp.post("/<int:job_id>/fail")
@require_print_token
def fail_job(job_id: int):
    job = db.session.get(PrintJob, job_id)
    if not job:
        return jsonify({"error": "Print job not found"}), 404

    data = request.get_json(silent=True) or {}
    error_msg = str(data.get("error", "Unknown printer error"))[:300]
    retry = bool(data.get("retry", False))

    job.attempts += 1
    job.last_error = error_msg
    job.status = "pending" if retry else "failed"
    db.session.commit()
    return jsonify({"id": job.id, "status": job.status, "attempts": job.attempts})
