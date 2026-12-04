"""Тексты бота (HTML). Короткие: не больше 3-4 строк на сообщение. Тот же текст - в эмуляторе public/bot/."""
from __future__ import annotations

import re
from datetime import datetime, timedelta
from html import escape

from . import pricing
from .config import Config
from .db import Appt


def greeting(cfg: Config) -> str:
    return (f"Здравствуйте! Это <b>{escape(cfg.business['name'])}</b> ✂️\n"
            "Посчитаю окрашивание за 20 секунд: цена «от-до» и что в неё входит.\n"
            "Запись - в dikidi.")


def menu() -> str:
    return "Чем помочь?"


def contacts(cfg: Config) -> str:
    b = cfg.business
    return (f"📍 {escape(b['city'])}, {escape(b['address'])}\n📞 {escape(b['phone'])}\n"
            f"💳 Оплата: {escape(cfg.payment_text)}")


def ask_length() -> str:
    return "🎨 Окрашивание. Какая длина волос?"


def ask_density(cfg: Config, length: str) -> str:
    return f"Длина: <b>{escape(cfg.lengths[length]['name'].lower())}</b>. Густота?"


def ask_technique() -> str:
    return "Какое окрашивание?"


def estimate(cfg: Config, sel: dict) -> str:
    q = pricing.quote(cfg.raw, sel["length"], sel["density"], sel["technique"], sel["extras"])
    cur = cfg.raw["currency"]
    t = cfg.techniques[sel["technique"]]
    head = (f"🎨 <b>{escape(t['name'])}</b> · {escape(cfg.lengths[sel['length']]['name'].lower())}"
            f" · {escape(cfg.densities[sel['density']]['name'].lower())}")
    lines = [head, f"<b>{pricing.fmt_range(q['min'], q['max'], cur)}</b> (примерно)", ""]
    lines += [f"• {escape(x['label'])}: {pricing.fmt_range(x['min'], x['max'], cur)}" for x in q["lines"]]
    lines += ["", "Что входит: " + escape(", ".join(i.lower() if n else i for n, i in enumerate(q["includes"]))) + ".",
              f"<i>{escape(cfg.raw['price_note'])}</i>"]
    return "\n".join(lines)


def estimate_short(cfg: Config, sel: dict) -> str:
    q = pricing.quote(cfg.raw, sel["length"], sel["density"], sel["technique"], sel["extras"])
    parts = [cfg.techniques[sel["technique"]]["name"], cfg.lengths[sel["length"]]["name"].lower(),
             cfg.densities[sel["density"]]["name"].lower()] + [cfg.extras[e]["name"].lower() for e in q["extras"]]
    return f"{' · '.join(parts)}: {pricing.fmt_range(q['min'], q['max'], cfg.raw['currency'])}"


def to_master_admin(cfg: Config, sel: dict, who: str, username: str | None, phone: str) -> str:
    contact = " · ".join(x for x in (f"@{username}" if username else "", phone) if x)
    return (f"🎨 <b>Расчёт от клиента</b>\n{escape(who)}{' · ' + escape(contact) if contact else ''}\n"
            f"{escape(estimate_short(cfg, sel))}\nСогласуйте цену до начала работы.")


def to_master_done() -> str:
    return "Отправили мастеру ✅\nМастер посмотрит и согласует цену до начала работы."


def ask_phone() -> str:
    return ("Чтобы салон мог предупредить вас в день записи (задержка, замена мастера),\n"
            "отправьте номер, на который записаны в dikidi 👇")


def phone_saved(n: int) -> str:
    tail = f" Нашли записей: {n}." if n else ""
    return f"Готово ✅ Если что-то изменится - напишем сюда заранее.{tail}"


# --- admin ---
def day_label(cfg: Config, day) -> str:
    return "сегодня" if day == cfg.today() else "завтра" if day == cfg.today() + timedelta(days=1) else day.strftime("%d.%m")


def admin_home(cfg: Config, today: list[Appt], tomorrow: list[Appt], sends: int) -> str:
    in_bot = sum(1 for a in today if a.tg_id or a.demo)
    return (f"🧑‍💼 <b>Администратор {escape(cfg.business['name'])}</b>\n"
            f"Сегодня клиентов: <b>{len(today)}</b>, в боте: {in_bot}. Завтра: {len(tomorrow)}.\n"
            f"Рассылок сегодня: {sends}.")


def add_help(cfg: Config, day_word: str) -> str:
    return (f"Клиенты на <b>{day_word}</b>: по одному в строке.\n"
            "<code>10:00 Ольга +375291112233 колорист корни</code>\n"
            "Время, имя, телефон, мастер (колорист / барбер / маникюр), услуга.")


def appt_line(cfg: Config, a: Appt) -> str:
    m = cfg.masters.get(a.master or "", {}).get("name", "мастер ?")
    mark = "✅" if a.tg_id else "🧪" if a.demo else "📞"
    return f"{mark} {a.time} {escape(a.name)} · {escape(m.lower())} · {escape(a.service)}"


def appts_list(cfg: Config, day, appts: list[Appt]) -> str:
    if not appts:
        return f"На {day_label(cfg, day)} клиентов нет."
    return (f"<b>Клиенты на {day_label(cfg, day)}</b>\n" + "\n".join(appt_line(cfg, a) for a in appts) +
            "\n\n✅ в боте · 🧪 демо-клиент · 📞 нет в боте - позвонить")


def added(cfg: Config, appts: list[Appt], bad: list[str]) -> str:
    s = f"Добавлено: {len(appts)}."
    if bad:
        s += "\nНе понял строки:\n" + "\n".join("• " + escape(b[:60]) for b in bad)
    return s


def render_template(cfg: Config, tid: str, a: Appt) -> str:
    t = cfg.templates[tid]
    master = cfg.masters.get(a.master or "", {}).get("name", "мастер")
    try:
        late = (datetime.strptime(a.time, "%H:%M") + timedelta(minutes=15)).strftime("%H:%M")
    except ValueError:
        late = a.time
    return t["text"].format(master=master, time=a.time, time_late=late)


def preview(cfg: Config, tid: str, master: str | None, appts: list[Appt]) -> str:
    t = cfg.templates[tid]
    who = f" · {cfg.masters[master]['name'].lower()}" if master else ""
    ok = [a for a in appts if a.tg_id or a.demo]
    call = [a for a in appts if not (a.tg_id or a.demo)]
    sample = render_template(cfg, tid, appts[0]) if appts else t["text"]
    s = (f"📣 <b>{escape(t['title'])}</b>{escape(who)}\n\n«{escape(sample)}»\n\n"
         f"Ответы клиента: {escape(' / '.join(r['text'] for r in t['replies']))}\n"
         f"Получат в Telegram: <b>{len(ok)}</b> из {len(appts)}.")
    if call:
        s += "\nПозвонить: " + ", ".join(f"{escape(a.name)} {a.time} {escape(a.phone)}" for a in call)
    return s


def broadcast_report(cfg: Config, tid: str, delivered: int, demo: int, failed: int, call: list[Appt]) -> str:
    s = f"✅ Отправлено: <b>{delivered + demo}</b>"
    if demo:
        s += f" (демо-клиентам: {demo})"
    if failed:
        s += f"\n⚠️ Не доставлено: {failed}"
    if call:
        s += "\n📞 Позвонить: " + ", ".join(f"{escape(a.name)} {a.time} {escape(a.phone)}" for a in call)
    return s + "\nОтветы клиентов придут сюда."


def reply_alert(cfg: Config, a: Appt, reply_text: str) -> str:
    return f"🔔 {escape(a.name)} ({a.time}): <b>{escape(reply_text)}</b>"


def log_line(cfg: Config, s, deliveries) -> str:
    t = cfg.templates.get(s["template"], {"title": s["template"]})
    sent = sum(1 for d in deliveries if d.status in ("sent", "demo"))
    replies = sum(1 for d in deliveries if d.reply)
    at = s["at"][11:16]
    title = re.sub(r"^\S+\s", "", t["title"])
    return f"{at} · {escape(title)} · {sent}/{len(deliveries)} доставлено · ответов {replies}"


def reminder(cfg: Config, a: Appt) -> str:
    b = cfg.business
    return escape(cfg.raw["reminder"]["text"].format(time=a.time, name=b["name"], service=a.service, city=b["city"],
                                                     address=b["address"], payment=cfg.payment_text))
