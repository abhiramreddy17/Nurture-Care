import logging

from database.db_connection import execute

log = logging.getLogger(__name__)


def notify(user_id, role, title, message="", email=None):
    """Store an in-app notification and optionally email it (if MAIL_SERVER is set)."""
    execute(
        "INSERT INTO notifications (user_id, user_role, title, message) VALUES (%s,%s,%s,%s)",
        (user_id, role, title[:150], message),
    )
    if email:
        try:
            from flask import current_app
            if current_app.config.get("MAIL_SERVER"):
                from flask_mail import Mail, Message
                Mail(current_app).send(Message(title, recipients=[email], body=message))
        except Exception:  # email must never break a booking
            log.exception("Could not send email notification")
