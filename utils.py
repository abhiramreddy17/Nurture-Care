import re
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from functools import wraps
from zoneinfo import ZoneInfo

from flask import current_app, jsonify, session
from flask.json.provider import DefaultJSONProvider

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class JSONProvider(DefaultJSONProvider):
    @staticmethod
    def default(o):
        if isinstance(o, datetime):
            return o.isoformat(sep=" ", timespec="seconds")
        if isinstance(o, date):
            return o.isoformat()
        if isinstance(o, timedelta):
            s = int(o.total_seconds())
            return f"{s // 3600:02d}:{(s % 3600) // 60:02d}"
        if isinstance(o, Decimal):
            return float(o)
        return DefaultJSONProvider.default(o)


def now():
    """Current naive local time in the clinic's timezone."""
    try:
        tz = ZoneInfo(current_app.config["APP_TIMEZONE"])
        return datetime.now(tz).replace(tzinfo=None)
    except Exception:
        return datetime.now()


def err(message, status=400, **extra):
    return jsonify({"error": message, **extra}), status


def parse_date(value):
    try:
        return datetime.strptime(str(value), "%Y-%m-%d").date()
    except ValueError:
        return None


def parse_time(value):
    for fmt in ("%H:%M", "%H:%M:%S"):
        try:
            return datetime.strptime(str(value), fmt).time()
        except ValueError:
            continue
    return None


def td_to_time(td):
    if isinstance(td, time):
        return td
    s = int(td.total_seconds())
    return time(s // 3600, (s % 3600) // 60)


def clean(value, max_len=255):
    """Trim a string and cap its length; returns '' for None."""
    return str(value or "").strip()[:max_len]


def valid_password(pw):
    return isinstance(pw, str) and len(pw) >= 8 and re.search(r"[A-Za-z]", pw) and re.search(r"\d", pw)


def current_user():
    if "user_id" in session and "role" in session:
        return {"id": session["user_id"], "role": session["role"]}
    return None


def login_required(*roles):
    def deco(fn):
        @wraps(fn)
        def wrapper(*a, **kw):
            user = current_user()
            if not user:
                return err("Please log in to continue.", 401)
            if roles and user["role"] not in roles:
                return err("You do not have permission to do this.", 403)
            return fn(*a, **kw)
        return wrapper
    return deco
