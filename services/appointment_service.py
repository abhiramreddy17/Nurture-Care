from datetime import datetime, timedelta

import mysql.connector
from database.db_connection import execute, fetch_all, fetch_one
from utils import now, td_to_time

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


class BookingError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.message, self.status = message, status


def generate_slots(doctor_id, day):
    """All slots for a doctor on a date with an `available` flag."""
    rows = fetch_all(
        "SELECT start_time, end_time, slot_duration_minutes FROM doctor_availability "
        "WHERE doctor_id=%s AND day_of_week=%s AND is_active=TRUE ORDER BY start_time",
        (doctor_id, DAYS[day.weekday()]),
    )
    taken = {
        td_to_time(r["start_time"]).strftime("%H:%M")
        for r in fetch_all(
            "SELECT start_time FROM appointments WHERE doctor_id=%s AND appointment_date=%s "
            "AND booking_status='confirmed'", (doctor_id, day))
    }
    current = now()
    slots = []
    for r in rows:
        step = timedelta(minutes=max(5, r["slot_duration_minutes"]))
        t = datetime.combine(day, td_to_time(r["start_time"]))
        end = datetime.combine(day, td_to_time(r["end_time"]))
        while t + step <= end:
            label = t.strftime("%H:%M")
            slots.append({
                "start_time": label,
                "end_time": (t + step).strftime("%H:%M"),
                "available": label not in taken and t > current,
            })
            t += step
    return slots


def book(patient_id, doctor_id, day, start, reason, appointment_type):
    """Create a confirmed appointment. Runs inside the request transaction."""
    # Serialise bookings per doctor, then re-check everything server-side.
    doctor = fetch_one(
        "SELECT doctor_id, consultation_fee, verification_status, account_status FROM doctors "
        "WHERE doctor_id=%s FOR UPDATE", (doctor_id,))
    if not doctor or doctor["verification_status"] != "approved" or doctor["account_status"] != "active":
        raise BookingError("This doctor is not available for booking.", 404)

    slot = next((s for s in generate_slots(doctor_id, day) if s["start_time"] == start), None)
    if not slot:
        raise BookingError("That time is not part of the doctor's schedule.")
    if not slot["available"]:
        raise BookingError("That slot is no longer available. Please choose another.", 409)

    overlap = fetch_one(
        "SELECT appointment_id FROM appointments WHERE doctor_id=%s AND appointment_date=%s "
        "AND booking_status='confirmed' AND start_time < %s AND end_time > %s",
        (doctor_id, day, slot["end_time"] + ":00", slot["start_time"] + ":00"))
    if overlap:
        raise BookingError("That slot is no longer available. Please choose another.", 409)

    try:
        appt_id = execute(
            "INSERT INTO appointments (patient_id, doctor_id, appointment_date, start_time, end_time, "
            "reason, appointment_type, consultation_fee, booking_status, created_at) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'confirmed',%s)",
            (patient_id, doctor_id, day, slot["start_time"], slot["end_time"], reason, appointment_type,
             doctor["consultation_fee"], now()))
    except mysql.connector.IntegrityError:  # unique index backstop
        raise BookingError("That slot was just taken. Please choose another.", 409)
    return appt_id


def visible_appointment(appt_id, user):
    """Fetch an appointment only if `user` may see it, else None."""
    sql = ("SELECT a.*, d.full_name AS doctor_name, p.full_name AS patient_name, s.name AS specialization "
           "FROM appointments a JOIN doctors d ON d.doctor_id=a.doctor_id "
           "JOIN patients p ON p.patient_id=a.patient_id "
           "JOIN specializations s ON s.specialization_id=d.specialization_id WHERE a.appointment_id=%s")
    row = fetch_one(sql, (appt_id,))
    if not row:
        return None
    role = user["role"]
    if role == "admin" or (role == "patient" and row["patient_id"] == user["id"]) \
            or (role == "doctor" and row["doctor_id"] == user["id"]):
        return row
    return None


def appointment_start(row):
    return datetime.combine(row["appointment_date"], td_to_time(row["start_time"]))
