"""MySQL access. Every query uses %s placeholders and returns dict rows."""
from contextlib import contextmanager

from flask import current_app, g


def _connect():
    factory = current_app.config.get("DB_FACTORY")
    if factory is not None:
        return factory()
    import pymysql

    cfg = current_app.config
    return pymysql.connect(
        host=cfg["DB_HOST"],
        port=cfg["DB_PORT"],
        user=cfg["DB_USER"],
        password=cfg["DB_PASSWORD"],
        database=cfg["DB_NAME"],
        charset=cfg.get("DB_CHARSET", "utf8mb4"),
        cursorclass=pymysql.cursors.DictCursor,
        autocommit=False,
    )


def get_db():
    if "db" not in g:
        g.db = _connect()
    return g.db


def close_db(_exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def query_one(sql, params=()):
    with get_db().cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchone()


def query_all(sql, params=()):
    with get_db().cursor() as cur:
        cur.execute(sql, params)
        return list(cur.fetchall())


def execute(sql, params=()):
    """Run one statement and commit. Returns lastrowid."""
    db = get_db()
    with db.cursor() as cur:
        cur.execute(sql, params)
        last_id = cur.lastrowid
    db.commit()
    return last_id


@contextmanager
def transaction():
    db = get_db()
    try:
        with db.cursor() as cur:
            yield cur
        db.commit()
    except Exception:
        db.rollback()
        raise
