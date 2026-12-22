"""Per-request MySQL connection. Each request is one transaction: committed
if the response is < 400, otherwise rolled back."""
import mysql.connector
from flask import current_app, g


def _connect(cfg, database=True):
    kwargs = dict(
        host=cfg["DB_HOST"], port=cfg["DB_PORT"],
        user=cfg["DB_USER"], password=cfg["DB_PASSWORD"],
        autocommit=False, charset="utf8mb4",
    )
    if database:
        kwargs["database"] = cfg["DB_NAME"]
    return mysql.connector.connect(**kwargs)


def get_db():
    if "db" not in g:
        g.db = _connect(current_app.config)
    return g.db


def fetch_all(sql, params=()):
    cur = get_db().cursor(dictionary=True)
    cur.execute(sql, params)
    rows = cur.fetchall()
    cur.close()
    return rows


def fetch_one(sql, params=()):
    rows = fetch_all(sql, params)
    return rows[0] if rows else None


def execute(sql, params=()):
    cur = get_db().cursor()
    cur.execute(sql, params)
    last_id, count = cur.lastrowid, cur.rowcount
    cur.close()
    return last_id if last_id else count


def finish_request(response):
    db = g.pop("db", None)
    if db is not None:
        try:
            if response.status_code < 400:
                db.commit()
            else:
                db.rollback()
        finally:
            db.close()
    return response


def teardown(exc):
    db = g.pop("db", None)
    if db is not None:
        try:
            db.rollback()
        finally:
            db.close()


def init_db(cfg):
    """Create the database (if needed) and apply schema.sql."""
    import os
    conn = _connect(cfg, database=False)
    cur = conn.cursor()
    cur.execute(f"CREATE DATABASE IF NOT EXISTS `{cfg['DB_NAME']}` CHARACTER SET utf8mb4")
    cur.execute(f"USE `{cfg['DB_NAME']}`")
    path = os.path.join(os.path.dirname(__file__), "schema.sql")
    with open(path, encoding="utf-8") as f:
        lines = [l for l in f.read().splitlines() if not l.strip().startswith("--")]
    for st in "\n".join(lines).split(";"):
        if st.strip():
            cur.execute(st.strip())
    conn.commit()
    cur.close()
    conn.close()
