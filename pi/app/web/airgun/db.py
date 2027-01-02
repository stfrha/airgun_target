"""Database: schema, migrations and queries. SQLite, positions in mm from the
window centre, x right and y up seen from the shooter. Times are UTC."""
import sqlite3
import time
import uuid
from datetime import datetime, timezone

# One entry per schema version. Never edit an entry that has been released:
# add a new one, so that existing databases are upgraded and keep their shots.
MIGRATIONS = [
    """
    CREATE TABLE shooter (
        id INTEGER PRIMARY KEY,
        name TEXT NOT NULL,
        full_name TEXT,
        birth_year INTEGER
    );
    CREATE TABLE location (
        id INTEGER PRIMARY KEY,
        name TEXT NOT NULL,
        latitude REAL, longitude REAL, altitude REAL
    );
    CREATE TABLE event (
        id INTEGER PRIMARY KEY,
        name TEXT NOT NULL,
        type TEXT,
        date TEXT NOT NULL,
        location_id INTEGER REFERENCES location(id),
        notes TEXT
    );
    CREATE TABLE session (
        id INTEGER PRIMARY KEY,
        event_id INTEGER NOT NULL REFERENCES event(id),
        round TEXT,
        started TEXT NOT NULL,
        active_shooter_id INTEGER NOT NULL REFERENCES shooter(id),
        mask_mm REAL,
        distance_m REAL,
        weapon TEXT,
        pellet TEXT,
        notes TEXT
    );
    CREATE TABLE session_shooter (
        session_id INTEGER NOT NULL REFERENCES session(id),
        shooter_id INTEGER NOT NULL REFERENCES shooter(id),
        position INTEGER NOT NULL,
        PRIMARY KEY (session_id, shooter_id)
    );
    CREATE TABLE shot (
        id INTEGER PRIMARY KEY,
        session_id INTEGER NOT NULL REFERENCES session(id),
        shooter_id INTEGER NOT NULL REFERENCES shooter(id),
        time TEXT NOT NULL,
        boot_id TEXT NOT NULL,
        mono_ms INTEGER NOT NULL,
        x REAL NOT NULL,
        y REAL NOT NULL,
        residual_us REAL,
        flags TEXT NOT NULL DEFAULT '',
        source TEXT NOT NULL
            CHECK (source IN ('pellet','inject','spark','replay','sim')),
        temperature_c REAL,
        vin REAL,
        feed_mm REAL,
        calibration TEXT,
        raw_ref TEXT
    );
    CREATE INDEX shot_session ON shot(session_id, id);
    """,
]

MAX_SHOOTERS = 8          # ATRQ-UEX20
RESIDUAL_LIMIT_US = 8.0   # same limit as python/agt_solve.py
SESSION_PAUSE_MIN = 30    # placeholder, ATRQ-UEX05 is still open


class NotFound(Exception):
    pass


class Invalid(Exception):
    pass


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


class Database:
    def __init__(self, path):
        self.boot_id = uuid.uuid4().hex[:12]
        self.con = sqlite3.connect(path, check_same_thread=False)
        self.con.row_factory = sqlite3.Row
        self.con.execute("PRAGMA foreign_keys = ON")
        self.con.execute("PRAGMA journal_mode = WAL")
        self.con.execute("PRAGMA synchronous = FULL")
        self._migrate()
        if not self.one("SELECT 1 FROM shooter"):
            with self.con:
                self.con.execute("INSERT INTO shooter(name) VALUES ('Shooter 1')")

    def _migrate(self):
        have = self.con.execute("PRAGMA user_version").fetchone()[0]
        if have > len(MIGRATIONS):
            raise RuntimeError("The database is newer than this program")
        for n, script in enumerate(MIGRATIONS[have:], have + 1):
            self.con.executescript(
                f"BEGIN; {script}; PRAGMA user_version = {n}; COMMIT;")

    def all(self, sql, *args):
        return [dict(r) for r in self.con.execute(sql, args)]

    def one(self, sql, *args):
        row = self.con.execute(sql, args).fetchone()
        return dict(row) if row else None

    def get(self, table, id_):
        row = self.one(f"SELECT * FROM {table} WHERE id = ?", id_)
        if not row:
            raise NotFound(f"There is no {table} {id_}")
        return row

    def update(self, table, id_, values, allowed):
        """Change the given columns. Unknown columns are refused."""
        bad = set(values) - set(allowed)
        if bad:
            raise Invalid("Cannot change " + ", ".join(sorted(bad)))
        self.get(table, id_)
        if values:
            cols = ", ".join(f"{c} = ?" for c in values)
            with self.con:
                self.con.execute(f"UPDATE {table} SET {cols} WHERE id = ?",
                                 [*values.values(), id_])
        return self.get(table, id_)

    # --- events and sessions: created by themselves, zero setup (ATRQ-UEX04)

    def latest_session(self):
        return self.one("SELECT * FROM session ORDER BY id DESC LIMIT 1")

    def new_event(self, name=None):
        today = time.strftime("%Y-%m-%d")
        with self.con:
            cur = self.con.execute(
                "INSERT INTO event(name, date) VALUES (?, ?)",
                (name or f"Shooting {today}", today))
        return self.new_session(cur.lastrowid)

    def new_session(self, event_id=None):
        """A new session keeps the shooters and settings of the previous one."""
        last = self.latest_session()
        if event_id is None:
            if not last:
                return self.new_event()
            event_id = last["event_id"]
        if last:
            shooters = [s["id"] for s in self.session_shooters(last["id"])]
            active = last["active_shooter_id"]
        else:
            shooters = [self.one("SELECT id FROM shooter ORDER BY id")["id"]]
            active = shooters[0]
        keep = ("mask_mm", "distance_m", "weapon", "pellet")
        with self.con:
            cur = self.con.execute(
                "INSERT INTO session(event_id, started, active_shooter_id,"
                " mask_mm, distance_m, weapon, pellet) VALUES (?,?,?,?,?,?,?)",
                (event_id, utc_now(), active,
                 *[last[k] if last else None for k in keep]))
            for n, shooter in enumerate(shooters):
                self.con.execute("INSERT INTO session_shooter VALUES (?,?,?)",
                                 (cur.lastrowid, shooter, n))
        return self.get("session", cur.lastrowid)

    def session_for_next_shot(self):
        """The current session, or a new one after a pause or on a new date."""
        s = self.latest_session()
        if not s:
            return self.new_event()
        last = self.one("SELECT time FROM shot WHERE session_id = ?"
                        " ORDER BY id DESC LIMIT 1", s["id"])
        if not last:
            return s
        if self.get("event", s["event_id"])["date"] != time.strftime("%Y-%m-%d"):
            return self.new_event()
        idle = (datetime.now(timezone.utc)
                - datetime.fromisoformat(last["time"])).total_seconds()
        return self.new_session() if idle > SESSION_PAUSE_MIN * 60 else s

    def session_shooters(self, session_id):
        return self.all(
            "SELECT p.*, ss.position FROM session_shooter ss JOIN shooter p"
            " ON p.id = ss.shooter_id WHERE session_id = ? ORDER BY position",
            session_id)

    def join(self, session_id, shooter_id, make_active=True):
        self.get("session", session_id)
        self.get("shooter", shooter_id)
        ids = [s["id"] for s in self.session_shooters(session_id)]
        if shooter_id not in ids and len(ids) >= MAX_SHOOTERS:
            raise Invalid(f"A session can have at most {MAX_SHOOTERS} shooters")
        with self.con:
            if shooter_id not in ids:
                self.con.execute(
                    "INSERT INTO session_shooter SELECT ?, ?,"
                    " COALESCE(MAX(position), -1) + 1 FROM session_shooter"
                    " WHERE session_id = ?",
                    (session_id, shooter_id, session_id))
            if make_active:
                self.con.execute(
                    "UPDATE session SET active_shooter_id = ? WHERE id = ?",
                    (shooter_id, session_id))

    def leave(self, session_id, shooter_id):
        """Take a shooter out of a session, if they have not shot in it."""
        ids = [s["id"] for s in self.session_shooters(session_id)]
        if shooter_id not in ids:
            raise NotFound("That shooter is not in the session")
        if self.one("SELECT 1 FROM shot WHERE session_id = ? AND shooter_id = ?",
                    session_id, shooter_id):
            raise Invalid("This shooter has shots in the session")
        ids.remove(shooter_id)
        if not ids:
            raise Invalid("A session needs at least one shooter")
        with self.con:
            self.con.execute(
                "UPDATE session SET active_shooter_id = ?"
                " WHERE id = ? AND active_shooter_id = ?",
                (ids[0], session_id, shooter_id))
            self.con.execute("DELETE FROM session_shooter WHERE session_id = ?"
                             " AND shooter_id = ?", (session_id, shooter_id))

    # --- shots

    def add_shot(self, x, y, source, **extra):
        """Store one shot. It is on disk when this returns (ATRQ-DAT01)."""
        s = self.session_for_next_shot()
        row = {"session_id": s["id"], "shooter_id": s["active_shooter_id"],
               "time": utc_now(), "boot_id": self.boot_id,
               "mono_ms": int(time.monotonic() * 1000),
               "x": x, "y": y, "source": source, **extra}
        with self.con:
            cur = self.con.execute(
                f"INSERT INTO shot({', '.join(row)})"
                f" VALUES ({', '.join('?' * len(row))})", list(row.values()))
        return self.get("shot", cur.lastrowid)

    def move_shot(self, shot_id, shooter_id):
        shot = self.get("shot", shot_id)
        self.join(shot["session_id"], shooter_id, make_active=False)
        return self.update("shot", shot_id, {"shooter_id": shooter_id},
                           ("shooter_id",))
