"""Инлайн-клавиатуры. Запись всегда ведёт в dikidi салона, своей записи у бота нет.

callback_data калькулятора несёт весь выбор (без FSM): cl:<длина> -> cd:<длина>:<густота> -> ct:<payload>,
где payload = c_<длина>_<густота>_<техника>[_<доп>...] (см. pricing.encode).
"""
from __future__ import annotations

from aiogram.types import InlineKeyboardButton as Btn
from aiogram.types import InlineKeyboardMarkup as Kb
from aiogram.types import KeyboardButton, ReplyKeyboardMarkup

from . import pricing
from .config import Config

BOOK = "🗓 Записаться в dikidi"


def book_btn(cfg: Config, text: str = BOOK) -> Btn:
    return Btn(text=text, url=cfg.booking_url)


def main_menu(cfg: Config) -> Kb:
    return Kb(inline_keyboard=[
        [Btn(text="🎨 Рассчитать окрашивание", callback_data="calc")],
        [book_btn(cfg, "🗓 Записаться"), Btn(text="📍 Адрес и оплата", callback_data="ad")],
        [Btn(text="🔔 Предупреждать меня о записи", callback_data="ph")],
    ])


def contacts_kb(cfg: Config) -> Kb:
    return Kb(inline_keyboard=[
        [Btn(text="🗺 Google Карты", url=cfg.business["maps"]["google"])],
        [book_btn(cfg)],
        [Btn(text="← Меню", callback_data="m")],
    ])


def lengths_kb(cfg: Config) -> Kb:
    ls = cfg.raw["lengths"]
    rows = [[Btn(text=f"{x['name']} · {x['hint']}", callback_data=f"cl:{x['id']}")] for x in ls]
    return Kb(inline_keyboard=rows)


def densities_kb(cfg: Config, length: str) -> Kb:
    return Kb(inline_keyboard=[[Btn(text=f"{d['name']} · {d['hint']}", callback_data=f"cd:{length}:{d['id']}")]
                               for d in cfg.raw["densities"]] + [[Btn(text="← Длина", callback_data="calc")]])


def techniques_kb(cfg: Config, length: str, density: str) -> Kb:
    rows = []
    for t in cfg.raw["techniques"]:
        q = pricing.quote(cfg.raw, length, density, t["id"])
        rows.append([Btn(text=f"{t['name']} · от {q['min']}", callback_data="ct:" + pricing.encode(length, density, t["id"]))])
    rows.append([Btn(text="← Густота", callback_data=f"cl:{length}")])
    return Kb(inline_keyboard=rows)


def estimate_kb(cfg: Config, sel: dict) -> Kb:
    L, D, T, ex = sel["length"], sel["density"], sel["technique"], sel["extras"]
    toggles = []
    for e in cfg.raw["extras"]:
        on = e["id"] in ex
        nxt = [x for x in ex if x != e["id"]] if on else ex + [e["id"]]
        a, z = e["price"][L]
        toggles.append(Btn(text=f"{'✅' if on else '▫️'} {e['name']} +{a}-{z}",
                           callback_data="ct:" + pricing.encode(L, D, T, nxt)))
    payload = pricing.encode(L, D, T, ex)
    return Kb(inline_keyboard=[
        toggles,
        [book_btn(cfg)],
        [Btn(text="📤 Отправить мастеру", callback_data="cm:" + payload)],
        [Btn(text="🔁 Пересчитать", callback_data="calc"), Btn(text="← Меню", callback_data="m")],
    ])


def phone_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text="📱 Отправить номер", request_contact=True)],
                                         [KeyboardButton(text="Пропустить")]],
                               resize_keyboard=True, one_time_keyboard=True)


def after_master_kb(cfg: Config) -> Kb:
    return Kb(inline_keyboard=[[book_btn(cfg)], [Btn(text="← Меню", callback_data="m")]])


def reply_kb(cfg: Config, tid: str, did: int) -> Kb:
    t = cfg.templates[tid]
    btns = [Btn(text=r["text"], callback_data=f"rp:{did}:{r['id']}") for r in t["replies"]]
    rows = [btns] if len(btns) <= 2 else [[b] for b in btns]
    return Kb(inline_keyboard=rows)


def move_kb(cfg: Config) -> Kb:
    return Kb(inline_keyboard=[[book_btn(cfg, "🗓 Выбрать время в dikidi")]])


# --- admin ---
def admin_kb(cfg: Config, n_today: int) -> Kb:
    return Kb(inline_keyboard=[
        [Btn(text=f"👥 Клиенты сегодня ({n_today})", callback_data="ap:today"), Btn(text="👥 Завтра", callback_data="ap:tomorrow")],
        [Btn(text="➕ На сегодня", callback_data="aa:today"), Btn(text="➕ На завтра", callback_data="aa:tomorrow")],
        [Btn(text="📣 Сообщить всем на сегодня", callback_data="nt")],
        [Btn(text="📜 Журнал рассылок", callback_data="lg")],
    ])


def templates_kb(cfg: Config) -> Kb:
    rows = [[Btn(text=t["button"], callback_data=f"nt:{t['id']}")] for t in cfg.raw["notify"]["templates"]]
    rows.append([Btn(text="← Назад", callback_data="ah")])
    return Kb(inline_keyboard=rows)


def masters_kb(cfg: Config, tid: str, counts: dict[str, int]) -> Kb:
    rows = [[Btn(text=f"{m['name']} · {counts[m['id']]} кл.", callback_data=f"nm:{tid}:{m['id']}")]
            for m in cfg.raw["masters"] if counts.get(m["id"])]
    rows.append([Btn(text="← Шаблоны", callback_data="nt")])
    return Kb(inline_keyboard=rows)


def confirm_kb(tid: str, master: str | None) -> Kb:
    return Kb(inline_keyboard=[[Btn(text="✅ Отправить", callback_data=f"ns:{tid}:{master or '-'}"),
                                Btn(text="← Отмена", callback_data="nt")]])


def back_admin_kb() -> Kb:
    return Kb(inline_keyboard=[[Btn(text="← Админ-меню", callback_data="ah")]])
