"""SQLite: клиенты бота, расчёты окрашивания, клиенты на день (вносит администратор), рассылки и ответы."""
from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from .config import Config

SCHEMA = """
CREATE TABLE IF NOT EXISTS clients (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL DEFAULT '', username TEXT, phone TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS estimates (
  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, payload TEXT NOT NULL,
  min INTEGER NOT NULL, max INTEGER NOT NULL, to_master INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS appts (
  id INTEGER PRIMARY KEY AUTOINCREMENT, day TEXT NOT NULL, time TEXT NOT NULL, name TEXT NOT NULL DEFAULT '',
  phone TEXT NOT NULL DEFAULT '', master TEXT, service TEXT NOT NULL DEFAULT '', tg_id INTEGER,
  demo INTEGER NOT NULL DEFAULT 0, reminded_at TEXT, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sends (
  id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, day TEXT NOT NULL, template TEXT NOT NULL,
  master TEXT, admin_id INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS deliveries (
  id INTEGER PRIMARY KEY AUTOINCREMENT, send_id INTEGER NOT NULL, appt_id INTEGER NOT NULL,
  status TEXT NOT NULL, reply TEXT, reply_at TEXT
);
CREATE INDEX IF NOT EXISTS ix_appts_day ON appts(day, time);
CREATE INDEX IF NOT EXISTS ix_deliv_send ON deliveries(send_id);
"""


def digits(phone: str) -> str:
    return re.sub(r"\D", "", phone or "")


def same_phone(a: str, b: str) -> bool:
    """Сравнение по последним 9 цифрам: +375 29 123-45-67 == 80291234567 == 291234567."""
    a, b = digits(a), digits(b)
    return len(a) >= 9 and len(b) >= 9 and a[-9:] == b[-9:]


@dataclass
class Appt:
    id: int
    day: str
    time: str
    name: str
    phone: str
    master: str | None
    service: str
    tg_id: int | None
    demo: bool
    reminded_at: str | None


@dataclass
class Delivery:
    id: int
    send_id: int
    appt_id: int
    status: str  # sent | demo | no_tg | failed
    reply: str | None


def _appt(r: sqlite3.Row) -> Appt:
    return Appt(r["id"], r["day"], r["time"], r["name"], r["phone"], r["master"], r["service"], r["tg_id"],
                bool(r["demo"]), r["reminded_at"])


def _deliv(r: sqlite3.Row) -> Delivery:
    return Delivery(r["id"], r["send_id"], r["appt_id"], r["status"], r["reply"])


class Repo:
    def __init__(self, cfg: Config, path: str | None = None):
        self.cfg = cfg
        path = path or cfg.db_path
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    def _now(self) -> str:
        return self.cfg.now().isoformat()

    # --- clients ---
    def touch_client(self, uid: int, name: str, username: str | None) -> None:
        self.db.execute(
            "INSERT INTO clients(id, name, username, created_at) VALUES(?,?,?,?) "
            "ON CONFLICT(id) DO UPDATE SET name=excluded.name, username=excluded.username",
            (uid, name, username, self._now()))
        self.db.commit()

    def client(self, uid: int) -> sqlite3.Row | None:
        return self.db.execute("SELECT * FROM clients WHERE id=?", (uid,)).fetchone()

    def set_phone(self, uid: int, phone: str) -> int:
        """Сохраняет телефон и привязывает к клиенту записи с этим номером. Возвращает число привязанных записей."""
        self.db.execute("UPDATE clients SET phone=? WHERE id=?", (phone, uid))
        n = 0
        for r in self.db.execute("SELECT id, phone FROM appts WHERE tg_id IS NULL").fetchall():
            if same_phone(r["phone"], phone):
                self.db.execute("UPDATE appts SET tg_id=? WHERE id=?", (uid, r["id"]))
                n += 1
        self.db.commit()
        return n

    def find_client_by_phone(self, phone: str) -> int | None:
        for r in self.db.execute("SELECT id, phone FROM clients WHERE phone<>''"):
            if same_phone(r["phone"], phone):
                return r["id"]
        return None

    # --- estimates ---
    def add_estimate(self, uid: int, payload: str, lo: int, hi: int, to_master: bool = False) -> int:
        cur = self.db.execute("INSERT INTO estimates(user_id, payload, min, max, to_master, created_at) VALUES(?,?,?,?,?,?)",
                              (uid, payload, lo, hi, int(to_master), self._now()))
        self.db.commit()
        return int(cur.lastrowid)

    def estimates_count(self) -> int:
        return self.db.execute("SELECT COUNT(*) FROM estimates").fetchone()[0]

    # --- appointments for a day ---
    def add_appt(self, day: date, time: str, name: str, phone: str, master: str | None, service: str,
                 tg_id: int | None = None, demo: bool = False) -> Appt:
        if tg_id is None and phone:
            tg_id = self.find_client_by_phone(phone)
        cur = self.db.execute(
            "INSERT INTO appts(day, time, name, phone, master, service, tg_id, demo, created_at) VALUES(?,?,?,?,?,?,?,?,?)",
            (day.isoformat(), time, name, phone, master, service, tg_id, int(demo), self._now()))
        self.db.commit()
        return self.appt(int(cur.lastrowid))

    def appt(self, aid: int) -> Appt | None:
        r = self.db.execute("SELECT * FROM appts WHERE id=?", (aid,)).fetchone()
        return _appt(r) if r else None

    def appts(self, day: date, master: str | None = None) -> list[Appt]:
        q, args = "SELECT * FROM appts WHERE day=?", [day.isoformat()]
        if master:
            q += " AND master=?"
            args.append(master)
        return [_appt(r) for r in self.db.execute(q + " ORDER BY time, id", args)]

    def appts_of(self, uid: int) -> list[Appt]:
        return [_appt(r) for r in self.db.execute("SELECT * FROM appts WHERE tg_id=? ORDER BY day, time", (uid,))]

    def clear_day(self, day: date) -> None:
        self.db.execute("DELETE FROM appts WHERE day=?", (day.isoformat(),))
        self.db.commit()

    def due_reminders(self, day: date) -> list[Appt]:
        return [_appt(r) for r in self.db.execute(
            "SELECT * FROM appts WHERE day=? AND tg_id IS NOT NULL AND reminded_at IS NULL ORDER BY time", (day.isoformat(),))]

    def mark_reminded(self, aid: int) -> None:
        self.db.execute("UPDATE appts SET reminded_at=? WHERE id=?", (self._now(), aid))
        self.db.commit()

    # --- sends (рассылки) ---
    def add_send(self, day: date, template: str, master: str | None, admin_id: int) -> int:
        cur = self.db.execute("INSERT INTO sends(at, day, template, master, admin_id) VALUES(?,?,?,?,?)",
                              (self._now(), day.isoformat(), template, master, admin_id))
        self.db.commit()
        return int(cur.lastrowid)

    def send(self, sid: int) -> sqlite3.Row | None:
        return self.db.execute("SELECT * FROM sends WHERE id=?", (sid,)).fetchone()

    def add_delivery(self, sid: int, aid: int, status: str) -> int:
        cur = self.db.execute("INSERT INTO deliveries(send_id, appt_id, status) VALUES(?,?,?)", (sid, aid, status))
        self.db.commit()
        return int(cur.lastrowid)

    def delivery(self, did: int) -> Delivery | None:
        r = self.db.execute("SELECT * FROM deliveries WHERE id=?", (did,)).fetchone()
        return _deliv(r) if r else None

    def deliveries(self, sid: int) -> list[Delivery]:
        return [_deliv(r) for r in self.db.execute("SELECT * FROM deliveries WHERE send_id=? ORDER BY id", (sid,))]

    def set_reply(self, did: int, reply: str) -> bool:
        """Первый ответ клиента фиксируется; повторное нажатие возвращает False."""
        cur = self.db.execute("UPDATE deliveries SET reply=?, reply_at=? WHERE id=? AND reply IS NULL",
                              (reply, self._now(), did))
        self.db.commit()
        return cur.rowcount > 0

    def recent_sends(self, limit: int = 10) -> list[sqlite3.Row]:
        return self.db.execute("SELECT * FROM sends ORDER BY id DESC LIMIT ?", (limit,)).fetchall()

    # --- demo ---
    def reset_user(self, uid: int) -> None:
        self.db.execute("DELETE FROM estimates WHERE user_id=?", (uid,))
        self.db.execute("DELETE FROM appts WHERE tg_id=? OR demo=1", (uid,))
        self.db.execute("DELETE FROM clients WHERE id=?", (uid,))
        self.db.commit()
