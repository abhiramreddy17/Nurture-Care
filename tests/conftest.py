import os
import sys
from datetime import timedelta

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from app import create_app  # noqa: E402
from database import db_connection  # noqa: E402
from utils import now  # noqa: E402

TEST_DB = os.getenv("TEST_DB_NAME", "nurture_care_test")
@pytest.fixture()
def app():
    overrides = dict(TESTING=True, DB_NAME=TEST_DB,
                                         DB_USER=os.getenv("DB_USER", "nurture"), DB_PASSWORD=os.getenv("DB_PASSWORD", "nurture_pw"),
                     DB_HOST=os.getenv("DB_HOST", "127.0.0.1"), SECRET_KEY="test")
    a = create_app(overrides)
    conn = db_connection._connect({**a.config, "DB_NAME": "mysql"}, database=True)
    conn.cursor().execute(f"DROP DATABASE IF EXISTS `{TEST_DB}`")
    conn.close()
    db_connection.init_db(a.config)
    from routes import auth_routes
    auth_routes._attempts.clear()
    return a


class Client:
    """Test client that handles the CSRF handshake like the browser does."""
    def __init__(self, app):
        self.c = app.test_client()
        self.token = self.c.get("/api/csrf").get_json()["token"]

    def _h(self):
        return {"X-CSRF-Token": self.token}

    def get(self, url, **kw):
        return self.c.get(url, **kw)

    def post(self, url, json=None, **kw):
        return self.c.post(url, json=json, headers=self._h(), **kw)

    def put(self, url, json=None):
        return self.c.put(url, json=json, headers=self._h())

    def delete(self, url):
        return self.c.delete(url, headers=self._h())

    def login(self, role, email, password):
        r = self.post("/api/login", {"role": role, "email": email, "password": password})
        if r.status_code == 200:
            self.token = r.get_json()["csrf"]
        return r


@pytest.fixture()
def client(app):
    return Client(app)


def make_client(app):
    return Client(app)


@pytest.fixture()
def world(app):
    """Seeds an admin, a specialization, an approved doctor with Mon-Sun availability, and two patients."""
    from werkzeug.security import generate_password_hash
    with app.app_context():
        from database.db_connection import execute, get_db
        pw = generate_password_hash("Passw0rd!")
        execute("INSERT INTO admins (full_name,email,password_hash) VALUES ('Admin','admin@t.io',%s)", (pw,))
        sid = execute("INSERT INTO specializations (name) VALUES ('Cardiology')")
        did = execute("INSERT INTO doctors (full_name,email,password_hash,specialization_id,consultation_fee,license_number,verification_status) "
                      "VALUES ('Dr Heart','doc@t.io',%s,%s,500,'L1','approved')", (pw, sid))
        did2 = execute("INSERT INTO doctors (full_name,email,password_hash,specialization_id,consultation_fee,license_number,verification_status) "
                       "VALUES ('Dr Other','doc2@t.io',%s,%s,300,'L2','approved')", (pw, sid))
        for d in (did, did2):
            for day in ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"):
                execute("INSERT INTO doctor_availability (doctor_id,day_of_week,start_time,end_time,slot_duration_minutes) "
                        "VALUES (%s,%s,'09:00','17:00',30)", (d, day))
        p1 = execute("INSERT INTO patients (full_name,email,password_hash) VALUES ('Pat One','p1@t.io',%s)", (pw,))
        p2 = execute("INSERT INTO patients (full_name,email,password_hash) VALUES ('Pat Two','p2@t.io',%s)", (pw,))
        get_db().commit()
    future = (now() + timedelta(days=5)).date().isoformat()
    return dict(doctor=did, doctor2=did2, p1=p1, p2=p2, date=future, spec=sid)


def login_as(app, role, email, password="Passw0rd!"):
    c = Client(app)
    assert c.login(role, email, password).status_code == 200
    return c


def book(c, doctor_id, date, start="10:00", **kw):
    return c.post("/api/appointments", {"doctor_id": doctor_id, "appointment_date": date, "start_time": start,
                                        "reason": "Chest pain checkup", "appointment_type": "offline", **kw})
