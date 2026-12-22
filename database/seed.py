from werkzeug.security import generate_password_hash

from database.db_connection import execute, fetch_one

SPECIALIZATIONS = [
    ("General Medicine", "Everyday health concerns and checkups."), ("Cardiology", "Heart and blood vessels."),
    ("Dermatology", "Skin, hair and nails."), ("Pediatrics", "Children's health."),
    ("Orthopedics", "Bones, joints and muscles."), ("Gynecology", "Women's reproductive health."),
    ("ENT", "Ear, nose and throat."), ("Psychiatry", "Mental health."),
]
DEMO_DOCTORS = [
    ("Dr. Meera Iyer", "meera@demo.nurturecare.local", "General Medicine", "MBBS, MD", 12, 500),
    ("Dr. Arjun Rao", "arjun@demo.nurturecare.local", "Cardiology", "MBBS, DM Cardiology", 15, 900),
    ("Dr. Sana Khan", "sana@demo.nurturecare.local", "Dermatology", "MBBS, MD Dermatology", 8, 700),
]


def seed(app, demo=False):
    with app.app_context():
        from database.db_connection import get_db
        for name, desc in SPECIALIZATIONS:
            if not fetch_one("SELECT 1 FROM specializations WHERE name=%s", (name,)):
                execute("INSERT INTO specializations (name, description) VALUES (%s,%s)", (name, desc))
        cfg = app.config
        if cfg["ADMIN_PASSWORD"] and not fetch_one("SELECT 1 FROM admins WHERE email=%s", (cfg["ADMIN_EMAIL"],)):
            execute("INSERT INTO admins (full_name, email, password_hash) VALUES (%s,%s,%s)",
                    ("Administrator", cfg["ADMIN_EMAIL"], generate_password_hash(cfg["ADMIN_PASSWORD"])))
            print("Admin created:", cfg["ADMIN_EMAIL"])
        elif not cfg["ADMIN_PASSWORD"]:
            print("ADMIN_PASSWORD not set; skipped creating the admin.")
        if demo:
            pw = generate_password_hash("Demo12345")
            for name, email, spec, qual, yrs, fee in DEMO_DOCTORS:
                if fetch_one("SELECT 1 FROM doctors WHERE email=%s", (email,)):
                    continue
                sid = fetch_one("SELECT specialization_id AS i FROM specializations WHERE name=%s", (spec,))["i"]
                did = execute(
                    "INSERT INTO doctors (full_name,email,password_hash,qualification,specialization_id,experience_years,"
                    "license_number,consultation_fee,clinic_address,verification_status) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,'approved')",
                    (name, email, pw, qual, sid, yrs, "DEMO-" + email[:4].upper(), fee, "12 Park Street, Kolkata"))
                for day in ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday"):
                    execute("INSERT INTO doctor_availability (doctor_id, day_of_week, start_time, end_time, slot_duration_minutes) "
                            "VALUES (%s,%s,'10:00','13:00',30)", (did, day))
            if not fetch_one("SELECT 1 FROM patients WHERE email=%s", ("patient@demo.nurturecare.local",)):
                execute("INSERT INTO patients (full_name,email,password_hash) VALUES (%s,%s,%s)",
                        ("Demo Patient", "patient@demo.nurturecare.local", pw))
            print("Demo data added (password for demo logins: Demo12345).")
        get_db().commit()
