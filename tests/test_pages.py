from conftest import login_as


def test_public_pages_render(client, world):
    for path in ("/", "/about", "/contact", "/doctors", f"/doctors/{world['doctor']}", "/login", "/register"):
        r = client.get(path)
        assert r.status_code == 200, path
        assert b"Content-Security-Policy" not in r.data  # header only, never in the markup


def test_dashboards_render_for_correct_role(app, world):
    for role, email, path in (("patient", "p1@t.io", "/patient"), ("doctor", "doc@t.io", "/doctor"), ("admin", "admin@t.io", "/admin")):
        c = login_as(app, role, email)
        assert c.get(path).status_code == 200
        assert c.get(f"/book/{world['doctor']}").status_code == (200 if role == "patient" else 403)


def test_security_headers_and_unknown_routes(client):
    r = client.get("/")
    assert r.headers["X-Frame-Options"] == "DENY" and "script-src 'self'" in r.headers["Content-Security-Policy"]
    assert client.get("/api/nope").get_json() == {"error": "Not found."}
    assert client.get("/nope").status_code == 404


def test_reports_and_stats(app, world):
    admin = login_as(app, "admin", "admin@t.io")
    assert admin.get("/api/admin/stats").get_json()["doctors"] == 2
    assert admin.get("/api/admin/reports?from=2026-01-01&to=2026-12-31").status_code == 200
    assert admin.get("/api/admin/reports?from=bad&to=2026-12-31").status_code == 400
