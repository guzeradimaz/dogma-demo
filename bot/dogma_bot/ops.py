"""Общие действия: разбор списка клиентов, рассылка «Сообщить всем на сегодня», ответы клиентов, напоминание накануне."""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from datetime import date, timedelta

from aiogram import Bot
from aiogram.types import User

from . import keyboards as kb
from . import texts
from .config import Config
from .db import Appt, Repo

log = logging.getLogger(__name__)

TIME_RE = re.compile(r"\b([01]?\d|2[0-3])[:.]([0-5]\d)\b")
PHONE_RE = re.compile(r"\+?\d[\d\s()\-]{7,}\d")


def user_name(u: User) -> str:
    return " ".join(x for x in (u.first_name, u.last_name) if x) or str(u.id)


@dataclass
class Parsed:
    time: str
    name: str
    phone: str
    master: str | None
    service: str


def find_master(cfg: Config, text: str) -> tuple[str | None, str]:
    """Мастер по ключевому слову (колорист / барбер / маникюр). Возвращает id и текст без найденного слова."""
    low = text.lower()
    for m in cfg.raw["masters"]:
        for k in m.get("keys", []):
            i = low.find(k)
            if i >= 0:
                # слово целиком, а не только ключ: «колористу» -> вырезаем до пробела
                j = low.find(" ", i)
                j = len(text) if j < 0 else j
                return m["id"], " ".join((text[:i] + text[j:]).split())
    return None, text


def parse_line(cfg: Config, line: str) -> Parsed | None:
    """«10:00 Ольга +375291112233 колорист корни» -> Parsed. Обязательны время и имя."""
    line = line.strip()
    tm = TIME_RE.search(line)
    if not tm:
        return None
    time = f"{int(tm.group(1)):02d}:{tm.group(2)}"
    rest = (line[:tm.start()] + " " + line[tm.end():]).strip()
    phone = ""
    pm = PHONE_RE.search(rest)
    if pm:
        phone = re.sub(r"[^\d+]", "", pm.group(0))
        name_part, tail = rest[:pm.start()].strip(), rest[pm.end():].strip()
    else:
        words = rest.split()
        name_part, tail = (words[0] if words else ""), " ".join(words[1:])
    master, tail = find_master(cfg, tail)
    if master is None:
        master, name_part = find_master(cfg, name_part)
    name = name_part.strip(" ,;-")
    if not name:
        return None
    return Parsed(time, name[:40], phone, master, tail.strip(" ,;-")[:60] or "услуга не указана")


def parse_lines(cfg: Config, text: str) -> tuple[list[Parsed], list[str]]:
    ok, bad = [], []
    for line in (text or "").splitlines():
        if not line.strip():
            continue
        p = parse_line(cfg, line)
        (ok.append(p) if p else bad.append(line.strip()))
    return ok, bad


def recipients(cfg: Config, repo: Repo, tid: str, master: str | None) -> list[Appt]:
    t = cfg.templates[tid]
    return repo.appts(cfg.today(), master if t.get("per_master") else None)


def master_counts(cfg: Config, repo: Repo) -> dict[str, int]:
    c: dict[str, int] = {}
    for a in repo.appts(cfg.today()):
        if a.master:
            c[a.master] = c.get(a.master, 0) + 1
    return c


async def broadcast(bot: Bot, cfg: Config, repo: Repo, tid: str, master: str | None, admin_id: int) -> tuple[int, str]:
    """Отправляет шаблон клиентам на сегодня. Демо-клиентам (без Telegram) - условно, в журнал."""
    appts = recipients(cfg, repo, tid, master)
    sid = repo.add_send(cfg.today(), tid, master, admin_id)
    delivered = demo = failed = 0
    call: list[Appt] = []
    for a in appts:
        if a.tg_id:
            did = repo.add_delivery(sid, a.id, "sent")
            try:
                await bot.send_message(a.tg_id, texts.render_template(cfg, tid, a), reply_markup=kb.reply_kb(cfg, tid, did))
                delivered += 1
            except Exception:  # noqa: BLE001 - клиент заблокировал бота: остальные получают своё
                log.exception("cannot notify %s", a.tg_id)
                repo.db.execute("UPDATE deliveries SET status='failed' WHERE id=?", (did,))
                repo.db.commit()
                failed += 1
                call.append(a)
        elif a.demo:
            repo.add_delivery(sid, a.id, "demo")
            demo += 1
        else:
            repo.add_delivery(sid, a.id, "no_tg")
            call.append(a)
    return sid, texts.broadcast_report(cfg, tid, delivered, demo, failed, call)


async def client_reply(bot: Bot, cfg: Config, repo: Repo, did: int, rid: str, uid: int) -> tuple[str, bool] | None:
    """Ответ клиента на рассылку: фиксирует, сообщает администраторам (если reply.alert). Возвращает (ack, move)."""
    d = repo.delivery(did)
    if not d:
        return None
    a = repo.appt(d.appt_id)
    if not a or a.tg_id != uid:
        return None
    s = repo.send(d.send_id)
    t = cfg.templates[s["template"]]
    r = next((x for x in t["replies"] if x["id"] == rid), None)
    if r is None:
        return None
    first = repo.set_reply(did, rid)
    if first and r.get("alert"):
        for admin in sorted(cfg.admin_ids | ({s["admin_id"]} if s["admin_id"] else set())):
            try:
                await bot.send_message(admin, texts.reply_alert(cfg, a, r["text"]))
            except Exception:  # noqa: BLE001
                log.exception("cannot alert admin %s", admin)
    ack = cfg.raw["notify"]["reply_ack"].get(rid, "Спасибо!")
    if not first:
        ack = "Ответ уже передан администратору."
    return ack, rid == "move" and first


async def send_reminders(bot: Bot, cfg: Config, repo: Repo, day: date | None = None, only: int | None = None) -> int:
    """Напоминание накануне: адрес и способы оплаты из config.json."""
    day = day or cfg.today() + timedelta(days=1)
    n = 0
    for a in repo.due_reminders(day):
        if only is not None and a.tg_id != only:
            continue
        try:
            await bot.send_message(a.tg_id, texts.reminder(cfg, a), reply_markup=kb.move_kb(cfg))
        except Exception:  # noqa: BLE001
            log.exception("reminder %s failed", a.id)
        repo.mark_reminded(a.id)
        n += 1
    return n
