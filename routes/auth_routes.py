import secrets
import time as _time

from flask import Blueprint, jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash

from database.db_connection import execute, fetch_one
from utils import EMAIL_RE, clean, current_user, err, valid_password

bp = Blueprint("auth", __name__, url_prefix="/api")

TABLES = {
    "patient": ("patients", "patient_id"),
    "doctor": ("doctors", "doctor_id"),
    "admin": ("admins", "admin_id"),
}
_DUMMY_HASH = generate_password_hash("not-a-real-password")
_attempts = {}  # (email, ip) -> [timestamps]; in-memory limiter, use Redis when running multiple workers
MAX_ATTEMPTS, WINDOW = 5, 15 * 60


def _locked(key):
    recent = [t for t in _attempts.get(key, []) if _time.time() - t < WINDOW]
    _attempts[key] = recent
    return len(recent) >= MAX_ATTEMPTS


@bp.get("/csrf")
def csrf():
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(32)
    return jsonify({"token": session["csrf"]})


@bp.post("/register")
def register():
    d = request.get_json(silent=True) or {}
    role = d.get("role", "patient")
    if role not in ("patient", "doctor"):
        return err("Only patient and doctor accounts can be registered here.", 403)
    name, email = clean(d.get("full_name"), 120), clean(d.get("email")).lower()
    if len(name) < 2:
        return err("Enter your full name.")
    if not EMAIL_RE.match(email):
        return err("Enter a valid email address.")
    if not valid_password(d.get("password")):
        return err("Password must be at least 8 characters and include a letter and a number.")
    phone = clean(d.get("phone"), 20)
    if phone and not phone.replace("+", "").replace(" ", "").replace("-", "").isdigit():
        return err("Phone number can contain digits, spaces, + and - only.")
    if fetch_one("SELECT 1 FROM patients WHERE email=%s UNION SELECT 1 FROM doctors WHERE email=%s "
                 "UNION SELECT 1 FROM admins WHERE email=%s", (email, email, email)):
        return err("An account with this email already exists.", 409)
    pw = generate_password_hash(d["password"])

    if role == "patient":
        uid = execute(
            "INSERT INTO patients (full_name,email,password_hash,phone,gender,city,state) VALUES (%s,%s,%s,%s,%s,%s,%s)",
            (name, email, pw, phone, clean(d.get("gender"), 30), clean(d.get("city"), 80), clean(d.get("state"), 80)))
        return jsonify({"message": "Account created.", "id": uid}), 201

    try:
        spec_id = int(d.get("specialization_id"))
        fee = round(float(d.get("consultation_fee", 0)), 2)
        years = int(d.get("experience_years", 0))
    except (TypeError, ValueError):
        return err("Specialization, experience and fee must be valid numbers.")
    if fee < 0 or years < 0:
        return err("Fee and experience cannot be negative.")
    if not fetch_one("SELECT 1 FROM specializations WHERE specialization_id=%s AND status='active'", (spec_id,)):
        return err("Choose a valid specialization.")
    license_no = clean(d.get("license_number"), 100)
    if not license_no:
        return err("A professional registration number is required for verification.")
    uid = execute(
        "INSERT INTO doctors (full_name,email,password_hash,phone,gender,qualification,specialization_id,"
        "experience_years,license_number,consultation_fee,clinic_address,verification_status) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'pending')",
        (name, email, pw, phone, clean(d.get("gender"), 30), clean(d.get("qualification"), 150), spec_id,
         years, license_no, fee, clean(d.get("clinic_address"), 1000)))
    return jsonify({"message": "Registration received. You can log in once an admin approves your profile.", "id": uid}), 201


@bp.post("/login")
def login():
    d = request.get_json(silent=True) or {}
    role, email = d.get("role"), clean(d.get("email")).lower()
    if role not in TABLES:
        return err("Choose a valid account type.")
    key = (email, request.remote_addr)
    if _locked(key):
        return err("Too many failed attempts. Try again in a few minutes.", 429)
    table, pk = TABLES[role]
    user = fetch_one(f"SELECT * FROM {table} WHERE email=%s", (email,))
    ok = check_password_hash(user["password_hash"] if user else _DUMMY_HASH, str(d.get("password", "")))
    if not (user and ok):
        _attempts.setdefault(key, []).append(_time.time())
        return err("Incorrect email or password.", 401)
    status = user.get("account_status") or user.get("status")
    if status != "active":
        return err("This account is inactive. Contact support.", 403)
    _attempts.pop(key, None)
    token = secrets.token_urlsafe(32)
    session.clear()  # avoid session fixation
    session.update(user_id=user[pk], role=role, name=user["full_name"], csrf=token)
    session.permanent = True
    return jsonify({"role": role, "name": user["full_name"], "csrf": token,
                    "verification_status": user.get("verification_status")})


@bp.post("/logout")
def logout():
    session.clear()
    return jsonify({"message": "Logged out."})


@bp.get("/me")
def me():
    u = current_user()
    if not u:
        return jsonify({"authenticated": False})
    extra = {}
    if u["role"] == "doctor":
        r = fetch_one("SELECT verification_status FROM doctors WHERE doctor_id=%s", (u["id"],))
        extra["verification_status"] = r and r["verification_status"]
    return jsonify({"authenticated": True, "role": u["role"], "id": u["id"], "name": session.get("name"), **extra})
