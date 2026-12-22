# Nurture Care

Online doctor appointment booking. Flask + MySQL + plain HTML/CSS/JavaScript.
Patients find doctors, pick a free slot and confirm their details: the booking is **confirmed instantly** and its status is shown. Doctors log in to see their booked patients, manage schedules, visits and prescriptions; admins verify doctors and monitor the platform. The consultation fee is shown but paid at the clinic (no online payment).

## Quick start

```bash
python -m venv venv && source venv/bin/activate      # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                  # then edit DB_*, SECRET_KEY, ADMIN_PASSWORD
flask --app app init-db                               # creates nurture_care_db and all tables
flask --app app seed --demo                           # specialties, the admin, and demo doctors/patient
flask --app app run                                   # http://127.0.0.1:5000
```

Demo logins (after `seed --demo`, development only): `patient@demo.nurturecare.local`, `meera@demo.nurturecare.local` (doctor), password `Demo12345`.
Admin: the `ADMIN_EMAIL` / `ADMIN_PASSWORD` from your `.env`.

## How booking works

1. The patient picks a doctor, a date and a free time, writes a reason and presses **Confirm booking**.
2. The server re-checks the slot, saves the appointment as **confirmed** and shows a confirmation screen with the status. Both patient and doctor get an in-app notification.
3. The doctor's dashboard (**Upcoming** tab) lists every booked patient with date, time, visit type, phone and reason. Past and cancelled visits are under **Past**.
4. Statuses: `confirmed` → `completed` / `no_show` (doctor, after the start time) or `cancelled` (patient/admin) / `rejected` (doctor cancels the visit). Cancelling frees the slot.

Other rules: doctor approval by an admin is mandatory before a doctor can be booked; rescheduling is not built (cancel and rebook).

## Guarantees

- **No double booking:** the booking transaction locks the doctor row and re-checks the slot; the `appointments` table also has `UNIQUE(doctor_id, appointment_date, start_time, active_slot)`, so MySQL itself rejects a second confirmed booking. Cancelled bookings free the slot.
- **Access control:** every route checks role and record ownership on the server. Patients see only their own appointments; a doctor sees only their own patients; doctor notes and patient phone numbers are shown to the treating doctor only.
- **Security basics:** Werkzeug password hashing, parameterized SQL, CSRF token on every state-changing request, login lockout after 5 failures, session fixation protection, strict CSP, no inline scripts, escaped output.
- **Transactions:** each request is one DB transaction; any 4xx/5xx response rolls it back.

## Tests

```bash
pytest            # needs MySQL/MariaDB reachable with the DB_* settings; uses a throwaway database nurture_care_test
```

34 tests cover auth, role isolation, CSRF, instant confirmation, concurrent double-booking, the unique index, cancellation, doctor visibility of patients and page access.

## API testing

Import `docs/Nurture_Care.postman_collection.json`. Log in first; Postman keeps the session cookie. For POST/PUT/DELETE, call `GET /api/csrf` and send the token in the `X-CSRF-Token` header (the collection's pre-request script does this).

## Layout

`app.py` app factory, pages, CLI · `config.py` env settings · `database/` schema, connection, seed · `routes/` API blueprints · `services/` booking and notification logic · `templates/` + `static/` frontend · `tests/`.
The suggested `models/` folder is left empty: SQL lives in routes/services to keep the code short.

## Before real patients use it

Run behind HTTPS with `SESSION_COOKIE_SECURE=1`, use a strong `SECRET_KEY`, move the login rate limiter to a shared store (Redis) if you run several workers, add database backups, and get a privacy review for health data.
