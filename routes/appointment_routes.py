from flask import Blueprint, jsonify, request

from database.db_connection import execute, fetch_all
from services import appointment_service as svc
from services.notification_service import notify
from utils import clean, current_user, err, login_required, now, parse_date

bp = Blueprint("appointments", __name__, url_prefix="/api")

LIST_SQL = ("SELECT a.appointment_id, a.patient_id, a.doctor_id, a.appointment_date, a.start_time, a.end_time, "
            "a.reason, a.appointment_type, a.consultation_fee, a.booking_status, a.created_at, "
            "{extra} d.full_name AS doctor_name, p.full_name AS patient_name, s.name AS specialization, "
            "(SELECT COUNT(*) FROM prescriptions r WHERE r.appointment_id=a.appointment_id) AS has_prescription, "
            "(SELECT COUNT(*) FROM feedback f WHERE f.appointment_id=a.appointment_id) AS has_feedback "
            "FROM appointments a JOIN doctors d ON d.doctor_id=a.doctor_id JOIN patients p ON p.patient_id=a.patient_id "
            "JOIN specializations s ON s.specialization_id=d.specialization_id")


def _public(row, role):
    row = dict(row)
    if role != "doctor":  # notes and patient contact details are for the treating doctor only
        row.pop("doctor_notes", None)
        row.pop("patient_phone", None)
    return row


@bp.post("/appointments")
@login_required("patient")
def create_appointment():
    user, d = current_user(), request.get_json(silent=True) or {}
    day, start = parse_date(d.get("appointment_date")), clean(d.get("start_time"), 5)
    try:
        doctor_id = int(d.get("doctor_id"))
    except (TypeError, ValueError):
        return err("Choose a doctor.")
    if not day or not start:
        return err("Choose a date and time.")
    if day < now().date():
        return err("You can't book a date in the past.")
    atype = d.get("appointment_type", "offline")
    if atype not in ("online", "offline"):
        return err("Appointment type must be online or offline.")
    reason = clean(d.get("reason"), 500)
    if len(reason) < 3:
        return err("Briefly describe the reason for your visit.")
    try:
        appt_id = svc.book(user["id"], doctor_id, day, start, reason, atype)
    except svc.BookingError as e:
        return err(e.message, e.status)
    notify(user["id"], "patient", "Appointment confirmed", f"Your appointment on {day} at {start} is confirmed.")
    notify(doctor_id, "doctor", "New booking", f"A patient booked {day} at {start}.")
    return jsonify({"appointment_id": appt_id, "booking_status": "confirmed"}), 201


@bp.get("/appointments")
@login_required()
def list_appointments():
    user = current_user()
    where, params = [], []
    col = {"patient": "a.patient_id", "doctor": "a.doctor_id"}.get(user["role"])
    if col:
        where.append(f"{col}=%s")
        params.append(user["id"])
    status = request.args.get("status")
    if status in ("confirmed", "completed", "cancelled", "rejected", "no_show"):
        where.append("a.booking_status=%s")
        params.append(status)
    extra = "a.doctor_notes, p.phone AS patient_phone," if user["role"] == "doctor" else ""
    sql = LIST_SQL.format(extra=extra) + (" WHERE " + " AND ".join(where) if where else "") + \
        " ORDER BY a.appointment_date DESC, a.start_time DESC LIMIT 500"
    return jsonify([_public(r, user["role"]) for r in fetch_all(sql, params)])


@bp.get("/appointments/<int:appt_id>")
@login_required()
def get_appointment(appt_id):
    user = current_user()
    row = svc.visible_appointment(appt_id, user)
    if not row:
        return err("Appointment not found.", 404)
    return jsonify(_public(row, user["role"]))


@bp.put("/appointments/<int:appt_id>")
@login_required()
def update_appointment(appt_id):
    user, d = current_user(), request.get_json(silent=True) or {}
    appt = svc.visible_appointment(appt_id, user)
    if not appt:
        return err("Appointment not found.", 404)
    current, target, role = appt["booking_status"], d.get("booking_status"), user["role"]

    if "doctor_notes" in d:
        if role != "doctor":
            return err("Only the treating doctor can edit consultation notes.", 403)
        execute("UPDATE appointments SET doctor_notes=%s WHERE appointment_id=%s", (clean(d["doctor_notes"], 5000), appt_id))
        if not target:
            return jsonify({"message": "Notes saved."})
    if not target:
        return err("Nothing to update.")

    allowed = {
        "patient": {"confirmed": ["cancelled"]},
        "doctor": {"confirmed": ["completed", "no_show", "rejected"]},
        "admin": {"confirmed": ["cancelled", "rejected", "completed", "no_show"]},
    }[role]
    if target not in allowed.get(current, []):
        return err(f"A {current} appointment can't be changed to {target}.", 409)
    if target in ("completed", "no_show") and svc.appointment_start(appt) > now():
        return err("You can only mark an appointment completed or no-show after it starts.", 409)

    execute("UPDATE appointments SET booking_status=%s WHERE appointment_id=%s", (target, appt_id))
    msg = f"Appointment on {appt['appointment_date']} is now {target}."
    if role != "patient":
        notify(appt["patient_id"], "patient", f"Appointment {target}", msg)
    if role != "doctor":
        notify(appt["doctor_id"], "doctor", f"Appointment {target}", msg)
    return jsonify({"message": f"Appointment {target}."})
