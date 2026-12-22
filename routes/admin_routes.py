from flask import Blueprint, jsonify, request

from database.db_connection import execute, fetch_all, fetch_one
from utils import clean, err, login_required, parse_date

bp = Blueprint("admin", __name__, url_prefix="/api/admin")


@bp.before_request
@login_required("admin")
def _guard():
    return None


@bp.get("/stats")
def stats():
    one = lambda sql: list(fetch_one(sql).values())[0]
    return jsonify({
        "patients": one("SELECT COUNT(*) FROM patients"),
        "doctors": one("SELECT COUNT(*) FROM doctors WHERE verification_status='approved'"),
        "pending_doctors": one("SELECT COUNT(*) FROM doctors WHERE verification_status='pending'"),
        "appointments": one("SELECT COUNT(*) FROM appointments"),
        "upcoming": one("SELECT COUNT(*) FROM appointments WHERE booking_status='confirmed' AND appointment_date >= CURDATE()"),
    })


@bp.get("/doctors")
def doctors():
    return jsonify(fetch_all(
        "SELECT d.doctor_id, d.full_name, d.email, d.phone, d.qualification, d.license_number, d.experience_years, "
        "d.consultation_fee, d.verification_status, d.account_status, d.created_at, s.name AS specialization "
        "FROM doctors d JOIN specializations s ON s.specialization_id=d.specialization_id "
        "ORDER BY FIELD(d.verification_status,'pending','approved','rejected'), d.full_name"))


@bp.get("/patients")
def patients():
    return jsonify(fetch_all("SELECT patient_id, full_name, email, phone, city, account_status, created_at "
                             "FROM patients ORDER BY created_at DESC LIMIT 500"))


@bp.put("/patients/<int:pid>")
def patient_status(pid):
    status = (request.get_json(silent=True) or {}).get("account_status")
    if status not in ("active", "inactive"):
        return err("Status must be active or inactive.")
    if not fetch_one("SELECT 1 FROM patients WHERE patient_id=%s", (pid,)):
        return err("Patient not found.", 404)
    execute("UPDATE patients SET account_status=%s WHERE patient_id=%s", (status, pid))
    return jsonify({"message": "Patient updated."})


@bp.get("/specializations")
def all_specializations():
    return jsonify(fetch_all("SELECT * FROM specializations ORDER BY name"))


@bp.post("/specializations")
def add_specialization():
    d = request.get_json(silent=True) or {}
    name = clean(d.get("name"), 100)
    if not name:
        return err("Enter a name.")
    if fetch_one("SELECT 1 FROM specializations WHERE name=%s", (name,)):
        return err("That specialization already exists.", 409)
    return jsonify({"id": execute("INSERT INTO specializations (name, description) VALUES (%s,%s)",
                                  (name, clean(d.get("description"), 1000)))}), 201


@bp.put("/specializations/<int:sid>")
def edit_specialization(sid):
    d = request.get_json(silent=True) or {}
    status = d.get("status", "active")
    if status not in ("active", "inactive"):
        return err("Status must be active or inactive.")
    execute("UPDATE specializations SET name=COALESCE(%s,name), description=COALESCE(%s,description), status=%s "
            "WHERE specialization_id=%s", (clean(d.get("name"), 100) or None, d.get("description"), status, sid))
    return jsonify({"message": "Specialization updated."})


@bp.get("/appointments")
def appointments():
    return jsonify(fetch_all(
        "SELECT a.appointment_id, a.appointment_date, a.start_time, a.booking_status, a.consultation_fee, "
        "d.full_name AS doctor_name, p.full_name AS patient_name FROM appointments a "
        "JOIN doctors d ON d.doctor_id=a.doctor_id JOIN patients p ON p.patient_id=a.patient_id "
        "ORDER BY a.appointment_date DESC, a.start_time DESC LIMIT 500"))


@bp.get("/reports")
def reports():
    start, end = parse_date(request.args.get("from")), parse_date(request.args.get("to"))
    if not start or not end or start > end:
        return err("Provide from and to dates (YYYY-MM-DD), with from on or before to.")
    by_status = fetch_all("SELECT booking_status, COUNT(*) AS count FROM appointments "
                          "WHERE appointment_date BETWEEN %s AND %s GROUP BY booking_status", (start, end))
    by_doctor = fetch_all(
        "SELECT d.full_name AS doctor, COUNT(*) AS appointments FROM appointments a "
        "JOIN doctors d ON d.doctor_id=a.doctor_id "
        "WHERE a.appointment_date BETWEEN %s AND %s AND a.booking_status IN ('confirmed','completed','no_show') "
        "GROUP BY d.doctor_id, d.full_name ORDER BY appointments DESC", (start, end))
    return jsonify({"by_status": by_status, "by_doctor": by_doctor})


@bp.post("/announcements")
def add_announcement():
    d = request.get_json(silent=True) or {}
    title = clean(d.get("title"), 150)
    if not title:
        return err("Enter a title.")
    return jsonify({"id": execute("INSERT INTO announcements (title, body) VALUES (%s,%s)",
                                  (title, clean(d.get("body"), 2000)))}), 201


@bp.delete("/announcements/<int:aid>")
def remove_announcement(aid):
    execute("UPDATE announcements SET is_active=FALSE WHERE announcement_id=%s", (aid,))
    return jsonify({"message": "Announcement removed."})
