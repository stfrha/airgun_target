"""The web API, independent of the web server. handle() is called by server.py
on the Pi and by backend.js in the phone's browser."""
import csv
import io
import json
import math
import os
import re
import sqlite3
from urllib.parse import parse_qsl, urlsplit

from . import VERSION, sim, stats
from .db import RESIDUAL_LIMIT_US, Database, Invalid, NotFound

ROUTES = []


def route(method, pattern, dev=False):
    def add(fn):
        ROUTES.append((method, re.compile(pattern.replace("<id>", r"(\d+)")), fn, dev))
        return fn
    return add


def text(body, key, required=False):
    value = body.get(key)
    if value is not None and not isinstance(value, str):
        raise Invalid(f"{key} must be text")
    value = (value or "").strip() or None
    if required and not value:
        raise Invalid(f"{key} is missing")
    return value


def number(body, key, low, high, whole=False):
    value = body.get(key)
    if value in (None, ""):
        return None
    try:
        value = int(value) if whole else float(value)
    except (TypeError, ValueError):
        raise Invalid(f"{key} must be a number") from None
    if not (math.isfinite(value) and low <= value <= high):
        raise Invalid(f"{key} must be between {low} and {high}")
    return value


def present(body, **readers):
    """Read only the fields that the request holds."""
    unknown = set(body) - set(readers)
    if unknown:
        raise Invalid("Unknown field: " + ", ".join(sorted(unknown)))
    return {k: read(body, k) for k, read in readers.items() if k in body}


class App:
    """dev=True adds simulated shots, SQL queries and reset. Never on a
    delivered box."""

    def __init__(self, db_path, dev=False):
        self.db_path, self.dev = db_path, dev
        self.db = Database(db_path)
        # Statistics use real shots only, except in development (ATRQ-DB07)
        self.sources = ("pellet", "sim") if dev else ("pellet",)

    def handle(self, method, url, body=None):
        """Returns (status, content type, text)."""
        parts = urlsplit(url)
        try:
            if body is not None and not isinstance(body, dict):
                raise Invalid("Expected a JSON object")
            for m, pattern, fn, dev in ROUTES:
                match = pattern.fullmatch(parts.path)
                if m == method and match and (self.dev or not dev):
                    result = fn(self, *map(int, match.groups()),
                                **({"body": body or {}} if method != "GET" else
                                   {"query": dict(parse_qsl(parts.query))}))
                    if isinstance(result, str):
                        return 200, "text/csv", result
                    return 200, "application/json", json.dumps(result)
            raise NotFound("No such address")
        except NotFound as e:
            status, error = 404, e
        except (Invalid, sqlite3.Error) as e:
            status, error = 400, e
        return status, "application/json", json.dumps({"error": str(error)})

    def handle_json(self, method, url, body_json):
        status, ctype, out = self.handle(
            method, url, json.loads(body_json) if body_json else None)
        return json.dumps({"status": status, "type": ctype, "text": out})

    def session_view(self, session):
        """Everything a page needs to show one session."""
        sid = session["id"]
        shots = self.db.all("SELECT * FROM shot WHERE session_id = ? ORDER BY id", sid)
        for s in shots:
            s["distance"] = math.hypot(s["x"], s["y"])
            s["uncertain"] = (s["residual_us"] or 0) > RESIDUAL_LIMIT_US
        counted = [s for s in shots if s["source"] in self.sources]
        shooters = self.db.session_shooters(sid)
        for p in shooters:
            p["stats"] = stats.group([s for s in counted if s["shooter_id"] == p["id"]])
        return {"session": session, "event": self.db.get("event", session["event_id"]),
                "number": self.db.one("SELECT COUNT(*) n FROM session WHERE event_id = ?"
                                      " AND id <= ?", session["event_id"], sid)["n"],
                "shooters": shooters, "shots": shots, "stats": stats.group(counted)}


@route("GET", "/api/info")
def info(app, query):
    return {"version": VERSION, "dev": app.dev,
            "schema": app.db.one("PRAGMA user_version")["user_version"]}


@route("GET", "/api/live")
def live(app, query):
    return app.session_view(app.db.latest_session() or app.db.new_event())


@route("POST", "/api/sessions")
def new_session(app, body):
    return app.session_view(app.db.new_session())


@route("POST", "/api/events")
def new_event(app, body):
    return app.session_view(app.db.new_event(text(body, "name")))


@route("GET", "/api/events")
def events(app, query):
    out = app.db.all("SELECT * FROM event ORDER BY id DESC")
    for e in out:
        e["sessions"] = app.db.all(
            "SELECT s.id, s.round, s.started, COUNT(t.id) shots,"
            " (SELECT group_concat(name, ', ') FROM (SELECT p.name FROM"
            "  session_shooter ss JOIN shooter p ON p.id = ss.shooter_id"
            "  WHERE ss.session_id = s.id ORDER BY ss.position)) shooters"
            " FROM session s LEFT JOIN shot t ON t.session_id = s.id"
            " WHERE s.event_id = ? GROUP BY s.id ORDER BY s.id", e["id"])
    return out


@route("PATCH", "/api/events/<id>")
def edit_event(app, id_, body):
    values = present(body, name=lambda b, k: text(b, k, True), type=text, notes=text)
    return app.db.update("event", id_, values, ("name", "type", "notes"))


@route("GET", "/api/sessions/<id>")
def session(app, id_, query):
    return app.session_view(app.db.get("session", id_))


@route("PATCH", "/api/sessions/<id>")
def edit_session(app, id_, body):
    values = present(
        body, round=text, weapon=text, pellet=text, notes=text,
        mask_mm=lambda b, k: number(b, k, 5, 140),
        distance_m=lambda b, k: number(b, k, 1, 100))
    app.db.update("session", id_, values,
                  ("round", "weapon", "pellet", "notes", "mask_mm", "distance_m"))
    return session(app, id_, {})


@route("PUT", "/api/sessions/<id>/shooters/<id>")
def join(app, session_id, shooter_id, body):
    """Add the shooter to the session if needed, and make them the next to shoot."""
    app.db.join(session_id, shooter_id)
    return session(app, session_id, {})


@route("DELETE", "/api/sessions/<id>/shooters/<id>")
def leave(app, session_id, shooter_id, body):
    app.db.leave(session_id, shooter_id)
    return session(app, session_id, {})


@route("GET", "/api/shooters")
def shooters(app, query):
    return app.db.all("SELECT p.*, COUNT(t.id) shots FROM shooter p LEFT JOIN shot t"
                      " ON t.shooter_id = p.id GROUP BY p.id ORDER BY p.name COLLATE NOCASE")


def shooter_values(body):
    return present(body, name=lambda b, k: text(b, k, True), full_name=text,
                   birth_year=lambda b, k: number(b, k, 1900, 2100, whole=True))


@route("POST", "/api/shooters")
def add_shooter(app, body):
    v = shooter_values({"name": None, **body})
    with app.db.con:
        cur = app.db.con.execute(
            "INSERT INTO shooter(name, full_name, birth_year) VALUES (?,?,?)",
            (v["name"], v.get("full_name"), v.get("birth_year")))
    return app.db.get("shooter", cur.lastrowid)


@route("PATCH", "/api/shooters/<id>")
def edit_shooter(app, id_, body):
    return app.db.update("shooter", id_, shooter_values(body),
                         ("name", "full_name", "birth_year"))


@route("PATCH", "/api/shots/<id>")
def move_shot(app, id_, body):
    shooter_id = number(body, "shooter_id", 1, 2**53, whole=True)
    if shooter_id is None:
        raise Invalid("shooter_id is missing")
    return app.db.move_shot(id_, shooter_id)


@route("GET", "/api/export.csv")
def export(app, query):
    """All shots, or those of ?session=, ?event= and ?shooter= (ATRQ-MNT04)."""
    where, args = ["1"], []
    for key, col in (("session", "t.session_id"), ("event", "s.event_id"),
                     ("shooter", "t.shooter_id")):
        if key in query:
            where.append(f"{col} = ?")
            args.append(number(query, key, 1, 2**53, whole=True))
    rows = app.db.all(
        "SELECT t.id shot, t.time, e.name event, t.session_id session, p.name shooter,"
        " t.x x_mm, t.y y_mm, t.residual_us, t.flags, t.source, s.mask_mm, s.distance_m,"
        " s.weapon, s.pellet, t.temperature_c, t.calibration FROM shot t"
        " JOIN session s ON s.id = t.session_id JOIN event e ON e.id = s.event_id"
        f" JOIN shooter p ON p.id = t.shooter_id WHERE {' AND '.join(where)} ORDER BY t.id",
        *args)
    out = io.StringIO()
    if rows:
        w = csv.DictWriter(out, rows[0])
        w.writeheader()
        w.writerows(rows)
    return out.getvalue()


# --- development only

@route("POST", "/api/dev/shot", dev=True)
def dev_shot(app, body):
    s = app.db.session_for_next_shot()
    shot = sim.shot(s["active_shooter_id"])
    for k in ("x", "y"):
        v = number(body, k, -70, 70)
        if v is not None:
            shot[k] = v
    app.db.add_shot(source="sim", **shot)
    return app.session_view(app.db.latest_session())


@route("GET", "/api/dev/tables", dev=True)
def dev_tables(app, query):
    names = app.db.all("SELECT name, sql FROM sqlite_master WHERE type = 'table' ORDER BY name")
    for t in names:
        t["rows"] = app.db.one(f"SELECT COUNT(*) n FROM {t['name']}")["n"]
    return names


@route("POST", "/api/dev/sql", dev=True)
def dev_sql(app, body):
    """Run one query. Read-only, so a typing error cannot destroy the shots."""
    con = app.db.con
    con.execute("PRAGMA query_only = ON")
    try:
        cur = con.execute(text(body, "sql", True))
        rows = [[v if not isinstance(v, bytes) else v.hex() for v in r]
                for r in cur.fetchmany(200)]
        return {"columns": [c[0] for c in cur.description or []], "rows": rows}
    finally:
        con.rollback()
        con.execute("PRAGMA query_only = OFF")


@route("POST", "/api/dev/reset", dev=True)
def dev_reset(app, body):
    app.db.con.close()
    for end in ("", "-wal", "-shm", "-journal"):
        if os.path.exists(app.db_path + end):
            os.remove(app.db_path + end)
    app.db = Database(app.db_path)
    return live(app, {})
