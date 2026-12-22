import hmac

import click
from flask import Flask, jsonify, redirect, render_template, request, session, url_for
from flask_cors import CORS

from config import Config
from database import db_connection
from routes import admin_routes, appointment_routes, auth_routes, doctor_routes, patient_routes
from utils import JSONProvider, current_user

CSRF_EXEMPT = set()


def create_app(overrides=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    if overrides:
        app.config.update(overrides)
    app.json = JSONProvider(app)
    CORS(app, origins=[], supports_credentials=False)  # same-origin only; add origins here if the UI moves

    for mod in (auth_routes, doctor_routes, appointment_routes, patient_routes, admin_routes):
        app.register_blueprint(mod.bp)

    app.after_request(db_connection.finish_request)
    app.teardown_appcontext(db_connection.teardown)

    @app.before_request
    def csrf_protect():
        if request.method in ("POST", "PUT", "PATCH", "DELETE") and request.path not in CSRF_EXEMPT:
            sent, expected = request.headers.get("X-CSRF-Token", ""), session.get("csrf", "")
            if not expected or not hmac.compare_digest(sent, expected):
                return jsonify({"error": "Your session expired. Refresh the page and try again."}), 403

    @app.after_request
    def security_headers(resp):
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "same-origin"
        resp.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self' https://fonts.googleapis.com; "
            "font-src https://fonts.gstatic.com; img-src 'self' data:")
        if request.path.startswith("/api/"):
            resp.headers["Cache-Control"] = "no-store"
        return resp

    def page(template, role=None, **ctx):
        """Render a page; send anonymous users to login and wrong roles to a 403 page."""
        user = current_user()
        if role:
            if not user:
                return redirect(url_for("login_page", next=request.full_path.rstrip("?")))
            if user["role"] != role:
                return render_template("error.html", code=403, message="You don't have access to this page."), 403
        return render_template(template, **ctx)

    pages = [("/", "index.html", None), ("/about", "about.html", None), ("/contact", "contact.html", None),
             ("/doctors", "doctors.html", None), ("/login", "login.html", None), ("/register", "register.html", None),
             ("/patient", "patient/dashboard.html", "patient"), ("/doctor", "doctor/dashboard.html", "doctor"),
             ("/admin", "admin/dashboard.html", "admin")]
    for path, tpl, role in pages:
        name = {"/": "index", "/patient": "patient_dashboard", "/doctor": "doctor_dashboard", "/admin": "admin_dashboard"}.get(path, path.strip("/") + "_page")
        app.add_url_rule(path, name, lambda t=tpl, r=role: page(t, r))

    @app.get("/doctors/<int:doctor_id>")
    def doctor_page(doctor_id):
        return page("doctor_detail.html", doctor_id=doctor_id)

    @app.get("/book/<int:doctor_id>")
    def book_page(doctor_id):
        return page("book_appointment.html", "patient", doctor_id=doctor_id)

    @app.errorhandler(404)
    def not_found(e):
        if request.path.startswith("/api/"):
            return jsonify({"error": "Not found."}), 404
        return render_template("error.html", code=404, message="We couldn't find that page."), 404

    @app.errorhandler(405)
    def bad_method(e):
        return jsonify({"error": "Method not allowed."}), 405

    @app.errorhandler(Exception)
    def server_error(e):
        from werkzeug.exceptions import HTTPException
        if isinstance(e, HTTPException):
            return jsonify({"error": e.description}), e.code
        app.logger.exception("Unhandled error")  # never echo internals or medical data to the client
        return jsonify({"error": "Something went wrong on our side. Please try again."}), 500

    @app.cli.command("init-db")
    def init_db_cmd():
        db_connection.init_db(app.config)
        click.echo("Database ready.")

    @app.cli.command("seed")
    @click.option("--demo", is_flag=True, help="Also add demo doctors and a demo patient (development only).")
    def seed_cmd(demo):
        from database.seed import seed
        seed(app, demo)

    return app


app = create_app() if __name__ != "__main__" else None

if __name__ == "__main__":
    create_app().run(debug=Config.DEBUG)
