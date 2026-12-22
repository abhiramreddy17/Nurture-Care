from conftest import Client, login_as

NEW = {"role": "patient", "full_name": "Asha Patel", "email": "asha@t.io", "password": "Secret123"}


def test_patient_registration_valid(client):
    r = client.post("/api/register", NEW)
    assert r.status_code == 201


def test_duplicate_email_rejected(client):
    client.post("/api/register", NEW)
    r = client.post("/api/register", {**NEW, "role": "patient"})
    assert r.status_code == 409 and "already exists" in r.get_json()["error"]


def test_weak_password_rejected(client):
    assert client.post("/api/register", {**NEW, "password": "short"}).status_code == 400


def test_cannot_self_register_as_admin(client):
    assert client.post("/api/register", {**NEW, "role": "admin"}).status_code == 403


def test_wrong_password_fails_safely(app, client, world):
    r = client.login("patient", "p1@t.io", "wrong-pass1")
    assert r.status_code == 401 and r.get_json()["error"] == "Incorrect email or password."
    # unknown email gives the identical message (no account enumeration)
    assert client.login("patient", "nobody@t.io", "wrong-pass1").get_json()["error"] == r.get_json()["error"]


def test_lockout_after_repeated_failures(client, world):
    for _ in range(5):
        client.login("patient", "p1@t.io", "bad-pass1")
    assert client.login("patient", "p1@t.io", "Passw0rd!").status_code == 429


def test_doctor_registration_stays_pending_until_approved(app, client, world):
    r = client.post("/api/register", {"role": "doctor", "full_name": "Dr New", "email": "new@t.io", "password": "Secret123",
                                      "specialization_id": world["spec"], "license_number": "LIC-9", "consultation_fee": 400})
    assert r.status_code == 201
    assert all(d["full_name"] != "Dr New" for d in client.get("/api/doctors").get_json())  # not publicly listed
    admin = login_as(app, "admin", "admin@t.io")
    new_id = next(d["doctor_id"] for d in admin.get("/api/admin/doctors").get_json() if d["email"] == "new@t.io")
    assert admin.put(f"/api/doctors/{new_id}", {"verification_status": "approved"}).status_code == 200
    assert any(d["full_name"] == "Dr New" for d in client.get("/api/doctors").get_json())


def test_public_doctor_list_hides_private_fields(client, world):
    d = client.get("/api/doctors").get_json()[0]
    assert not {"email", "password_hash", "license_number", "phone"} & set(d)


def test_patient_cannot_open_admin_api_or_page(app, world):
    p = login_as(app, "patient", "p1@t.io")
    assert p.get("/api/admin/stats").status_code == 403
    assert p.get("/admin").status_code == 403


def test_anonymous_redirected_to_login(client):
    r = client.get("/patient")
    assert r.status_code == 302 and "/login" in r.headers["Location"]


def test_csrf_required_for_state_changes(app, world):
    c = app.test_client()
    r = c.post("/api/login", json={"role": "patient", "email": "p1@t.io", "password": "Passw0rd!"})
    assert r.status_code == 403


def test_logout_ends_session(app, world):
    p = login_as(app, "patient", "p1@t.io")
    assert p.get("/api/appointments").status_code == 200
    p.post("/api/logout")
    assert p.get("/api/appointments").status_code == 401


def test_sql_injection_in_search_is_harmless(client, world):
    r = client.get("/api/doctors?q=' OR 1=1 --")
    assert r.status_code == 200 and r.get_json() == []
