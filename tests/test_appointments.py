import threading
from datetime import timedelta

from conftest import book, login_as, make_client
from utils import now


def test_slots_listed_and_booked_slot_disappears(app, world):
    p1 = login_as(app, "patient", "p1@t.io")
    slots = p1.get(f"/api/doctors/{world['doctor']}/slots?date={world['date']}").get_json()
    assert any(s["start_time"] == "10:00" and s["available"] for s in slots)
    assert book(p1, world["doctor"], world["date"]).status_code == 201
    slots = p1.get(f"/api/doctors/{world['doctor']}/slots?date={world['date']}").get_json()
    assert next(s for s in slots if s["start_time"] == "10:00")["available"] is False


def test_patient_books_and_is_confirmed_immediately(app, world):
    p1 = login_as(app, "patient", "p1@t.io")
    r = book(p1, world["doctor"], world["date"])
    assert r.status_code == 201 and r.get_json()["booking_status"] == "confirmed"
    appt = p1.get("/api/appointments").get_json()[0]
    assert appt["booking_status"] == "confirmed"  # confirmed instantly, no payment step
    assert appt["consultation_fee"] == 500  # fee comes from the doctor record, not the browser


def test_two_users_same_slot_only_one_succeeds(app, world):
    a, b = login_as(app, "patient", "p1@t.io"), login_as(app, "patient", "p2@t.io")
    assert book(a, world["doctor"], world["date"]).status_code == 201
    r = book(b, world["doctor"], world["date"])
    assert r.status_code == 409


def test_concurrent_requests_cannot_double_book(app, world):
    clients = [login_as(app, "patient", e) for e in ("p1@t.io", "p2@t.io", "p1@t.io", "p2@t.io")]
    results = []

    def go(c):
        results.append(book(c, world["doctor"], world["date"], "11:00").status_code)
    threads = [threading.Thread(target=go, args=(c,)) for c in clients]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sorted(results).count(201) == 1 and results.count(409) == 3


def test_database_unique_index_blocks_duplicate_active_slot(app, world):
    import mysql.connector
    import pytest
    from database.db_connection import execute
    with app.app_context():
        sql = ("INSERT INTO appointments (patient_id,doctor_id,appointment_date,start_time,end_time,booking_status) "
               "VALUES (%s,%s,%s,'12:00','12:30','confirmed')")
        execute(sql, (world["p1"], world["doctor"], world["date"]))
        with pytest.raises(mysql.connector.IntegrityError):
            execute(sql, (world["p2"], world["doctor"], world["date"]))
        # a cancelled booking does NOT hold the slot
        execute(sql.replace("'confirmed'", "'cancelled'"), (world["p2"], world["doctor"], world["date"]))


def test_slot_outside_schedule_rejected(app, world):
    p1 = login_as(app, "patient", "p1@t.io")
    assert book(p1, world["doctor"], world["date"], "03:00").status_code == 400
    assert book(p1, world["doctor"], world["date"], "10:10").status_code == 400


def test_past_date_rejected(app, world):
    p1 = login_as(app, "patient", "p1@t.io")
    yesterday = (now() - timedelta(days=1)).date().isoformat()
    assert book(p1, world["doctor"], yesterday).status_code == 400


def test_unapproved_doctor_cannot_be_booked(app, world):
    admin = login_as(app, "admin", "admin@t.io")
    admin.put(f"/api/doctors/{world['doctor']}", {"verification_status": "rejected"})
    p1 = login_as(app, "patient", "p1@t.io")
    assert book(p1, world["doctor"], world["date"]).status_code == 404


def test_privacy_patients_only_see_their_own(app, world):
    a, b = login_as(app, "patient", "p1@t.io"), login_as(app, "patient", "p2@t.io")
    appt_id = book(a, world["doctor"], world["date"]).get_json()["appointment_id"]
    assert b.get("/api/appointments").get_json() == []
    assert b.get(f"/api/appointments/{appt_id}").status_code == 404
    assert b.put(f"/api/appointments/{appt_id}", {"booking_status": "cancelled"}).status_code == 404


def test_doctor_cannot_touch_unrelated_doctors_appointment(app, world):
    p1 = login_as(app, "patient", "p1@t.io")
    appt_id = book(p1, world["doctor"], world["date"]).get_json()["appointment_id"]
    other = login_as(app, "doctor", "doc2@t.io")
    assert other.get("/api/appointments").get_json() == []
    assert other.put(f"/api/appointments/{appt_id}", {"booking_status": "rejected"}).status_code == 404
    assert other.put(f"/api/appointments/{appt_id}", {"doctor_notes": "x"}).status_code == 404


def test_patients_never_see_doctor_notes(app, world):
    from database.db_connection import execute, get_db
    p1 = login_as(app, "patient", "p1@t.io")
    appt_id = book(p1, world["doctor"], world["date"]).get_json()["appointment_id"]
    with app.app_context():
        execute("UPDATE appointments SET doctor_notes='private' WHERE appointment_id=%s", (appt_id,))
        get_db().commit()
    assert "doctor_notes" not in p1.get("/api/appointments").get_json()[0]
    doc = login_as(app, "doctor", "doc@t.io")
    assert doc.get("/api/appointments").get_json()[0]["doctor_notes"] == "private"


def test_completed_only_after_start_and_prescription_flow(app, world):
    from database.db_connection import execute, get_db
    p1 = login_as(app, "patient", "p1@t.io")
    appt_id = book(p1, world["doctor"], world["date"]).get_json()["appointment_id"]
    doc = login_as(app, "doctor", "doc@t.io")
    assert doc.put(f"/api/appointments/{appt_id}", {"booking_status": "completed"}).status_code == 409  # future
    assert doc.post("/api/prescriptions", {"appointment_id": appt_id, "medicines": [{"name": "X"}]}).status_code == 409
    with app.app_context():
        execute("UPDATE appointments SET appointment_date=%s WHERE appointment_id=%s", ((now() - timedelta(days=1)).date(), appt_id))
        get_db().commit()
    assert doc.put(f"/api/appointments/{appt_id}", {"booking_status": "completed"}).status_code == 200
    rx = doc.post("/api/prescriptions", {"appointment_id": appt_id, "diagnosis": "Mild",
                                         "medicines": [{"name": "Paracetamol", "dosage": "500mg", "frequency": "BD", "duration": "3 days"}]})
    assert rx.status_code == 201
    assert p1.get("/api/prescriptions").get_json()[0]["medicine_name"] == "Paracetamol"
    assert login_as(app, "patient", "p2@t.io").get("/api/prescriptions").get_json() == []
    assert p1.post("/api/feedback", {"appointment_id": appt_id, "rating": 5, "comments": "Great"}).status_code == 201
    assert p1.post("/api/feedback", {"appointment_id": appt_id, "rating": 4}).status_code == 409


def test_feedback_requires_completed_appointment(app, world):
    p1 = login_as(app, "patient", "p1@t.io")
    appt_id = book(p1, world["doctor"], world["date"]).get_json()["appointment_id"]
    assert p1.post("/api/feedback", {"appointment_id": appt_id, "rating": 5}).status_code == 409


def test_doctor_sees_booked_patients_with_contact_and_reason(app, world):
    from database.db_connection import execute, get_db
    with app.app_context():
        execute("UPDATE patients SET phone='9876543210' WHERE patient_id=%s", (world["p1"],))
        get_db().commit()
    p1, p2 = login_as(app, "patient", "p1@t.io"), login_as(app, "patient", "p2@t.io")
    book(p1, world["doctor"], world["date"], "10:00")
    book(p2, world["doctor"], world["date"], "10:30")
    book(p2, world["doctor2"], world["date"], "10:00")
    doc = login_as(app, "doctor", "doc@t.io")
    rows = doc.get("/api/appointments").get_json()
    assert {r["patient_name"] for r in rows} == {"Pat One", "Pat Two"} and len(rows) == 2  # only their own bookings
    mine = next(r for r in rows if r["patient_name"] == "Pat One")
    assert mine["patient_phone"] == "9876543210" and mine["reason"] and mine["booking_status"] == "confirmed"
    assert "patient_phone" not in p1.get("/api/appointments").get_json()[0]  # contact info not echoed to patients


def test_patient_cancel_frees_slot_and_double_cancel_blocked(app, world):
    p1, p2 = login_as(app, "patient", "p1@t.io"), login_as(app, "patient", "p2@t.io")
    appt_id = book(p1, world["doctor"], world["date"]).get_json()["appointment_id"]
    assert p1.put(f"/api/appointments/{appt_id}", {"booking_status": "cancelled"}).status_code == 200
    assert p1.put(f"/api/appointments/{appt_id}", {"booking_status": "cancelled"}).status_code == 409
    assert book(p2, world["doctor"], world["date"]).status_code == 201  # slot is free again


def test_doctor_can_cancel_visit_and_patient_is_notified(app, world):
    p1 = login_as(app, "patient", "p1@t.io")
    appt_id = book(p1, world["doctor"], world["date"]).get_json()["appointment_id"]
    doc = login_as(app, "doctor", "doc@t.io")
    assert doc.put(f"/api/appointments/{appt_id}", {"booking_status": "rejected"}).status_code == 200
    assert any(n["title"] == "Appointment rejected" for n in p1.get("/api/notifications").get_json())
    assert doc.get("/api/notifications").get_json()[-1]["title"] == "New booking"


def test_booking_notifies_both_sides(app, world):
    p1 = login_as(app, "patient", "p1@t.io")
    book(p1, world["doctor"], world["date"])
    assert p1.get("/api/notifications").get_json()[0]["title"] == "Appointment confirmed"
    assert login_as(app, "doctor", "doc@t.io").get("/api/notifications").get_json()[0]["title"] == "New booking"
