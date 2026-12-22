from flask import Blueprint, jsonify, request

from database.db_connection import execute, fetch_all, fetch_one
from utils import clean, current_user, err, login_required, parse_date

bp = Blueprint("patient", __name__, url_prefix="/api")


@bp.get("/patient/profile")
@login_required("patient")
def get_profile():
    return jsonify(fetch_one(
        "SELECT patient_id, full_name, email, phone, date_of_birth, gender, blood_group, address, city, state, pincode "
        "FROM patients WHERE patient_id=%s", (current_user()["id"],)))


@bp.put("/patient/profile")
@login_required("patient")
def update_profile():
    d, fields = request.get_json(silent=True) or {}, {}
    for col, n in (("full_name", 120), ("phone", 20), ("gender", 30), ("blood_group", 5), ("address", 1000),
                   ("city", 80), ("state", 80), ("pincode", 12)):
        if col in d:
            fields[col] = clean(d[col], n) or None
    if "date_of_birth" in d:
        dob = parse_date(d["date_of_birth"]) if d["date_of_birth"] else None
        if d["date_of_birth"] and not dob:
            return err("Date of birth must be YYYY-MM-DD.")
        fields["date_of_birth"] = dob
    if fields.get("full_name", "ok") is None or len(fields.get("full_name", "ok")) < 2:
        return err("Enter your full name.")
    if not fields:
        return err("Nothing to update.")
    execute("UPDATE patients SET " + ", ".join(f"{k}=%s" for k in fields) + " WHERE patient_id=%s",
            list(fields.values()) + [current_user()["id"]])
    return jsonify({"message": "Profile updated."})


@bp.post("/prescriptions")
@login_required("doctor")
def create_prescription():
    user, d = current_user(), request.get_json(silent=True) or {}
    appt = fetch_one("SELECT * FROM appointments WHERE appointment_id=%s AND doctor_id=%s",
                     (d.get("appointment_id"), user["id"]))
    if not appt:
        return err("Appointment not found.", 404)
    if appt["booking_status"] != "completed":
        return err("Prescriptions can only be written for completed consultations.", 409)
    meds = d.get("medicines")
    if not isinstance(meds, list) or not 1 <= len(meds) <= 20 or not all(clean(m.get("name")) for m in meds):
        return err("Add at least one medicine with a name.")
    diagnosis = clean(d.get("diagnosis"), 2000)
    for m in meds:
        execute("INSERT INTO prescriptions (appointment_id, patient_id, doctor_id, diagnosis, medicine_name, dosage, "
                "frequency, duration, instructions) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (appt["appointment_id"], appt["patient_id"], user["id"], diagnosis, clean(m["name"], 150),
                 clean(m.get("dosage"), 100), clean(m.get("frequency"), 100), clean(m.get("duration"), 100),
                 clean(m.get("instructions"), 1000)))
    from services.notification_service import notify
    notify(appt["patient_id"], "patient", "New prescription", "Your doctor added a prescription to your completed visit.")
    return jsonify({"message": "Prescription saved."}), 201


@bp.get("/prescriptions")
@login_required("patient", "doctor")
def list_prescriptions():
    user = current_user()
    col = "r.patient_id" if user["role"] == "patient" else "r.doctor_id"
    return jsonify(fetch_all(
        "SELECT r.prescription_id, r.appointment_id, r.diagnosis, r.medicine_name, r.dosage, r.frequency, r.duration, "
        "r.instructions, r.created_at, d.full_name AS doctor_name, p.full_name AS patient_name, a.appointment_date "
        f"FROM prescriptions r JOIN doctors d ON d.doctor_id=r.doctor_id JOIN patients p ON p.patient_id=r.patient_id "
        f"JOIN appointments a ON a.appointment_id=r.appointment_id WHERE {col}=%s ORDER BY r.created_at DESC, r.prescription_id",
        (user["id"],)))


@bp.post("/feedback")
@login_required("patient")
def feedback():
    user, d = current_user(), request.get_json(silent=True) or {}
    appt = fetch_one("SELECT * FROM appointments WHERE appointment_id=%s AND patient_id=%s", (d.get("appointment_id"), user["id"]))
    if not appt:
        return err("Appointment not found.", 404)
    if appt["booking_status"] != "completed":
        return err("You can review a doctor after the appointment is completed.", 409)
    try:
        rating = int(d.get("rating"))
    except (TypeError, ValueError):
        rating = 0
    if not 1 <= rating <= 5:
        return err("Rating must be between 1 and 5.")
    if fetch_one("SELECT 1 FROM feedback WHERE appointment_id=%s", (appt["appointment_id"],)):
        return err("You've already reviewed this appointment.", 409)
    execute("INSERT INTO feedback (patient_id, doctor_id, appointment_id, rating, comments) VALUES (%s,%s,%s,%s,%s)",
            (user["id"], appt["doctor_id"], appt["appointment_id"], rating, clean(d.get("comments"), 1000)))
    return jsonify({"message": "Thanks for your feedback."}), 201


@bp.get("/notifications")
@login_required()
def notifications():
    u = current_user()
    return jsonify(fetch_all("SELECT notification_id, title, message, is_read, created_at FROM notifications "
                             "WHERE user_role=%s AND user_id=%s ORDER BY notification_id DESC LIMIT 50", (u["role"], u["id"])))


@bp.post("/notifications/read")
@login_required()
def mark_read():
    u = current_user()
    execute("UPDATE notifications SET is_read=TRUE WHERE user_role=%s AND user_id=%s", (u["role"], u["id"]))
    return jsonify({"message": "Marked as read."})


@bp.get("/announcements")
def announcements():
    return jsonify(fetch_all("SELECT announcement_id, title, body, created_at FROM announcements "
                             "WHERE is_active=TRUE ORDER BY announcement_id DESC LIMIT 5"))
