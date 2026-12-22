from flask import Blueprint, jsonify, request

from database.db_connection import execute, fetch_all, fetch_one
from services.appointment_service import DAYS, generate_slots
from utils import clean, current_user, err, login_required, parse_date, parse_time

bp = Blueprint("doctors", __name__, url_prefix="/api")

PUBLIC_COLS = ("d.doctor_id, d.full_name, d.gender, d.qualification, d.experience_years, d.consultation_fee, "
               "d.profile_image, d.clinic_address, d.specialization_id, s.name AS specialization, "
               "(SELECT ROUND(AVG(rating),1) FROM feedback f WHERE f.doctor_id=d.doctor_id) AS avg_rating, "
               "(SELECT COUNT(*) FROM feedback f WHERE f.doctor_id=d.doctor_id) AS review_count")
BASE = ("FROM doctors d JOIN specializations s ON s.specialization_id=d.specialization_id "
        "WHERE d.verification_status='approved' AND d.account_status='active'")


@bp.get("/specializations")
def specializations():
    return jsonify(fetch_all("SELECT specialization_id, name, description, status FROM specializations "
                             "WHERE status='active' ORDER BY name"))


@bp.get("/doctors")
def list_doctors():
    q, spec = clean(request.args.get("q"), 100), request.args.get("specialization_id")
    sql, params = f"SELECT {PUBLIC_COLS} {BASE}", []
    if q:
        like = f"%{q}%"
        sql += " AND (d.full_name LIKE %s OR s.name LIKE %s)"
        params += [like, like]
    if spec and spec.isdigit():
        sql += " AND d.specialization_id=%s"
        params.append(int(spec))
    return jsonify(fetch_all(sql + " ORDER BY d.full_name", params))


@bp.get("/doctors/<int:doctor_id>")
def doctor_detail(doctor_id):
    row = fetch_one(f"SELECT {PUBLIC_COLS} {BASE} AND d.doctor_id=%s", (doctor_id,))
    if not row:
        return err("Doctor not found.", 404)
    row["availability"] = fetch_all(
        "SELECT day_of_week, start_time, end_time, slot_duration_minutes FROM doctor_availability "
        "WHERE doctor_id=%s AND is_active=TRUE", (doctor_id,))
    row["reviews"] = fetch_all(
        "SELECT f.rating, f.comments, f.created_at, SUBSTRING_INDEX(p.full_name,' ',1) AS patient "
        "FROM feedback f JOIN patients p ON p.patient_id=f.patient_id WHERE f.doctor_id=%s "
        "ORDER BY f.created_at DESC LIMIT 10", (doctor_id,))
    return jsonify(row)


@bp.get("/doctors/<int:doctor_id>/slots")
def slots(doctor_id):
    day = parse_date(request.args.get("date"))
    if not day:
        return err("Provide a date as YYYY-MM-DD.")
    if not fetch_one("SELECT 1 FROM doctors WHERE doctor_id=%s AND verification_status='approved' "
                     "AND account_status='active'", (doctor_id,)):
        return err("Doctor not found.", 404)
    return jsonify(generate_slots(doctor_id, day))


@bp.post("/doctors")
@login_required("admin")
def create_doctor():
    from werkzeug.security import generate_password_hash
    from utils import EMAIL_RE, valid_password
    d = request.get_json(silent=True) or {}
    email = clean(d.get("email")).lower()
    if not EMAIL_RE.match(email) or not valid_password(d.get("password")) or len(clean(d.get("full_name"))) < 2:
        return err("Name, valid email and a password (8+ chars with a letter and number) are required.")
    try:
        spec, fee = int(d["specialization_id"]), round(float(d.get("consultation_fee", 0)), 2)
    except (KeyError, TypeError, ValueError):
        return err("Specialization and fee are required.")
    if fetch_one("SELECT 1 FROM patients WHERE email=%s UNION SELECT 1 FROM doctors WHERE email=%s "
                 "UNION SELECT 1 FROM admins WHERE email=%s", (email, email, email)):
        return err("An account with this email already exists.", 409)
    new_id = execute(
        "INSERT INTO doctors (full_name,email,password_hash,phone,qualification,specialization_id,experience_years,"
        "license_number,consultation_fee,clinic_address,verification_status) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'approved')",
        (clean(d["full_name"], 120), email, generate_password_hash(d["password"]), clean(d.get("phone"), 20),
         clean(d.get("qualification"), 150), spec, int(d.get("experience_years", 0)),
         clean(d.get("license_number"), 100), fee, clean(d.get("clinic_address"), 1000)))
    return jsonify({"id": new_id}), 201


@bp.get("/doctors/me")
@login_required("doctor")
def my_profile():
    from flask import session
    return jsonify(fetch_one(
        "SELECT doctor_id, full_name, email, phone, gender, qualification, specialization_id, experience_years, "
        "license_number, consultation_fee, clinic_address, verification_status, account_status "
        "FROM doctors WHERE doctor_id=%s", (session["user_id"],)))


@bp.put("/doctors/<int:doctor_id>")
@login_required("admin", "doctor")
def update_doctor(doctor_id):
    user = current_user()
    if user["role"] == "doctor" and user["id"] != doctor_id:
        return err("You can only edit your own profile.", 403)
    current = fetch_one("SELECT * FROM doctors WHERE doctor_id=%s", (doctor_id,))
    if not current:
        return err("Doctor not found.", 404)
    d = request.get_json(silent=True) or {}
    fields = {}
    for col, n in (("full_name", 120), ("phone", 20), ("gender", 30), ("qualification", 150),
                   ("clinic_address", 1000), ("license_number", 100)):
        if col in d:
            fields[col] = clean(d[col], n)
    try:
        if "consultation_fee" in d:
            fields["consultation_fee"] = round(float(d["consultation_fee"]), 2)
        if "experience_years" in d:
            fields["experience_years"] = int(d["experience_years"])
        if "specialization_id" in d:
            fields["specialization_id"] = int(d["specialization_id"])
    except (TypeError, ValueError):
        return err("Fee, experience and specialization must be numbers.")
    if any(fields.get(k, 0) < 0 for k in ("consultation_fee", "experience_years")):
        return err("Fee and experience cannot be negative.")
    if user["role"] == "admin":
        if d.get("verification_status") in ("pending", "approved", "rejected"):
            fields["verification_status"] = d["verification_status"]
        if d.get("account_status") in ("active", "inactive"):
            fields["account_status"] = d["account_status"]
    elif "license_number" in fields and fields["license_number"] != current["license_number"]:
        fields["verification_status"] = "pending"  # changed licence must be re-verified
    if not fields:
        return err("Nothing to update.")
    execute("UPDATE doctors SET " + ", ".join(f"{k}=%s" for k in fields) + " WHERE doctor_id=%s",
            list(fields.values()) + [doctor_id])
    if "verification_status" in fields and user["role"] == "admin":
        from services.notification_service import notify
        notify(doctor_id, "doctor", f"Profile {fields['verification_status']}",
               "An administrator reviewed your professional details.", current["email"])
    return jsonify({"message": "Doctor updated."})


@bp.delete("/doctors/<int:doctor_id>")
@login_required("admin")
def delete_doctor(doctor_id):
    if fetch_one("SELECT 1 FROM appointments WHERE doctor_id=%s LIMIT 1", (doctor_id,)):
        return err("This doctor has appointment history. Deactivate the account instead.", 409)
    if not execute("DELETE FROM doctors WHERE doctor_id=%s", (doctor_id,)):
        return err("Doctor not found.", 404)
    return jsonify({"message": "Doctor removed."})


@bp.get("/doctors/me/availability")
@login_required("doctor")
def my_availability():
    from flask import session
    return jsonify(fetch_all(
        "SELECT day_of_week, start_time, end_time, slot_duration_minutes, is_active FROM doctor_availability "
        "WHERE doctor_id=%s ORDER BY FIELD(day_of_week,'Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'), start_time",
        (session["user_id"],)))


@bp.put("/doctors/me/availability")
@login_required("doctor")
def set_availability():
    from flask import session
    rows = (request.get_json(silent=True) or {}).get("schedule")
    if not isinstance(rows, list) or len(rows) > 30:
        return err("Send a schedule list.")
    parsed = []
    for r in rows:
        day, st, en = r.get("day_of_week"), parse_time(r.get("start_time")), parse_time(r.get("end_time"))
        try:
            dur = int(r.get("slot_duration_minutes", 30))
        except (TypeError, ValueError):
            return err("Slot length must be a number.")
        if day not in DAYS or not st or not en or st >= en or not 10 <= dur <= 120:
            return err("Each block needs a day, a start before the end, and a slot length of 10-120 minutes.")
        parsed.append((day, st.strftime("%H:%M"), en.strftime("%H:%M"), dur))
    for i, a in enumerate(parsed):
        for b in parsed[i + 1:]:
            if a[0] == b[0] and a[1] < b[2] and b[1] < a[2]:
                return err(f"Overlapping blocks on {a[0]}.")
    execute("DELETE FROM doctor_availability WHERE doctor_id=%s", (session["user_id"],))
    for day, st, en, dur in parsed:
        execute("INSERT INTO doctor_availability (doctor_id, day_of_week, start_time, end_time, slot_duration_minutes) "
                "VALUES (%s,%s,%s,%s,%s)", (session["user_id"], day, st, en, dur))
    return jsonify({"message": "Availability saved."})
