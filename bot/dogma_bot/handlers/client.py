"""Клиент: меню, калькулятор окрашивания (длина × густота × техника × доп.), отправка расчёта мастеру,
телефон для оповещений, ответы на рассылку салона."""
from __future__ import annotations

import re

from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandObject, CommandStart, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message, ReplyKeyboardRemove

from .. import keyboards as kb
from .. import ops, pricing, texts
from ..config import Config
from ..db import Repo
from ..states import Client

router = Router(name="client")


def _seen(repo: Repo, u) -> None:
    repo.touch_client(u.id, ops.user_name(u), u.username)


@router.message(CommandStart())
async def start(m: Message, cfg: Config, repo: Repo, state: FSMContext, command: CommandObject):
    await state.clear()
    _seen(repo, m.from_user)
    sel = pricing.decode(cfg.raw, command.args)
    if sel:  # пришли с сайта: «Отправить себе / мастеру» -> сразу расчёт
        await m.answer(texts.estimate(cfg, sel), reply_markup=kb.estimate_kb(cfg, sel))
        return
    await m.answer(texts.greeting(cfg), reply_markup=kb.main_menu(cfg))


@router.message(Command("menu"))
async def menu_cmd(m: Message, cfg: Config, state: FSMContext):
    await state.clear()
    await m.answer(texts.menu(), reply_markup=kb.main_menu(cfg))


@router.callback_query(F.data == "m")
async def menu_cb(c: CallbackQuery, cfg: Config, state: FSMContext):
    await state.clear()
    await c.answer()
    await c.message.answer(texts.menu(), reply_markup=kb.main_menu(cfg))


@router.callback_query(F.data == "ad")
async def contacts(c: CallbackQuery, cfg: Config):
    await c.answer()
    await c.message.answer(texts.contacts(cfg), reply_markup=kb.contacts_kb(cfg))


# --- калькулятор ---
@router.message(Command("calc"))
@router.callback_query(F.data == "calc")
async def calc(event, cfg: Config):
    if isinstance(event, CallbackQuery):
        await event.answer()
        event = event.message
    await event.answer(texts.ask_length(), reply_markup=kb.lengths_kb(cfg))


@router.callback_query(F.data.startswith("cl:"))
async def calc_length(c: CallbackQuery, cfg: Config):
    length = c.data[3:]
    await c.answer()
    if length in cfg.lengths:
        await c.message.answer(texts.ask_density(cfg, length), reply_markup=kb.densities_kb(cfg, length))


@router.callback_query(F.data.startswith("cd:"))
async def calc_density(c: CallbackQuery, cfg: Config):
    _, length, density = (c.data.split(":") + ["", ""])[:3]
    await c.answer()
    if length in cfg.lengths and density in cfg.densities:
        await c.message.answer(texts.ask_technique(), reply_markup=kb.techniques_kb(cfg, length, density))


@router.callback_query(F.data.startswith("ct:"))
async def calc_result(c: CallbackQuery, cfg: Config, repo: Repo):
    sel = pricing.decode(cfg.raw, c.data[3:])
    await c.answer()
    if not sel:
        return
    text, markup = texts.estimate(cfg, sel), kb.estimate_kb(cfg, sel)
    if c.message.text and c.message.text.startswith("🎨") and "примерно" in c.message.text:
        # переключили «уход / тонирование» - правим то же сообщение, а не плодим новые
        await c.message.edit_text(text, reply_markup=markup)
        return
    q = pricing.quote(cfg.raw, **sel)
    repo.add_estimate(c.from_user.id, pricing.encode(**sel), q["min"], q["max"])
    await c.message.answer(text, reply_markup=markup)


async def _to_master(bot: Bot, cfg: Config, repo: Repo, u, sel: dict) -> None:
    cl = repo.client(u.id)
    phone = cl["phone"] if cl else ""
    q = pricing.quote(cfg.raw, **sel)
    repo.add_estimate(u.id, pricing.encode(**sel), q["min"], q["max"], to_master=True)
    for admin in sorted(cfg.admin_ids):
        try:
            await bot.send_message(admin, texts.to_master_admin(cfg, sel, ops.user_name(u), u.username, phone))
        except Exception:  # noqa: BLE001
            pass


@router.callback_query(F.data.startswith("cm:"))
async def to_master(c: CallbackQuery, bot: Bot, cfg: Config, repo: Repo, state: FSMContext):
    sel = pricing.decode(cfg.raw, c.data[3:])
    await c.answer()
    if not sel:
        return
    _seen(repo, c.from_user)
    cl = repo.client(c.from_user.id)
    if cl and cl["phone"]:
        await _to_master(bot, cfg, repo, c.from_user, sel)
        await c.message.answer(texts.to_master_done(), reply_markup=kb.after_master_kb(cfg))
        return
    await state.set_state(Client.phone)
    await state.update_data(sel=sel)
    await c.message.answer(texts.ask_phone(), reply_markup=kb.phone_kb())


# --- телефон для оповещений ---
@router.callback_query(F.data == "ph")
async def phone_entry(c: CallbackQuery, repo: Repo, state: FSMContext):
    await c.answer()
    _seen(repo, c.from_user)
    await state.set_state(Client.phone)
    await state.update_data(sel=None)
    await c.message.answer(texts.ask_phone(), reply_markup=kb.phone_kb())


async def _phone_done(m: Message, bot: Bot, cfg: Config, repo: Repo, state: FSMContext, phone: str | None):
    data = await state.get_data()
    await state.clear()
    n = repo.set_phone(m.from_user.id, phone) if phone else 0
    sel = data.get("sel")
    if sel:
        await _to_master(bot, cfg, repo, m.from_user, sel)
        await m.answer(texts.to_master_done(), reply_markup=ReplyKeyboardRemove())
    if phone:
        await m.answer(texts.phone_saved(n), reply_markup=ReplyKeyboardRemove() if not sel else None)
    await m.answer(texts.menu(), reply_markup=kb.main_menu(cfg))


@router.message(StateFilter(Client.phone), F.contact)
async def phone_contact(m: Message, bot: Bot, cfg: Config, repo: Repo, state: FSMContext):
    await _phone_done(m, bot, cfg, repo, state, m.contact.phone_number)


@router.message(StateFilter(Client.phone), F.text)
async def phone_text(m: Message, bot: Bot, cfg: Config, repo: Repo, state: FSMContext):
    t = m.text.strip()
    if t.lower() == "пропустить":
        await _phone_done(m, bot, cfg, repo, state, None)
        return
    if len(re.sub(r"\D", "", t)) < 9:
        await m.answer("Не похоже на номер. Нажмите «📱 Отправить номер» или «Пропустить».")
        return
    await _phone_done(m, bot, cfg, repo, state, t[:20])


# --- ответы на рассылку салона ---
@router.callback_query(F.data.startswith("rp:"))
async def reply(c: CallbackQuery, bot: Bot, cfg: Config, repo: Repo):
    try:
        _, did, rid = c.data.split(":")
        res = await ops.client_reply(bot, cfg, repo, int(did), rid, c.from_user.id)
    except ValueError:
        res = None
    await c.answer()
    if not res:
        return
    ack, move = res
    try:
        await c.message.edit_reply_markup(reply_markup=None)
    except Exception:  # noqa: BLE001 - сообщение старое или уже без кнопок
        pass
    await c.message.answer(ack, reply_markup=kb.move_kb(cfg) if move else None)


@router.message(F.text & ~F.text.startswith("/"))
async def free_text(m: Message, cfg: Config):
    t = m.text.lower()
    if any(k in t for k in ("окраш", "цвет", "мелир", "корн", "сколько", "цена", "стоит")):
        await m.answer(texts.ask_length(), reply_markup=kb.lengths_kb(cfg))
        return
    await m.answer(texts.menu(), reply_markup=kb.main_menu(cfg))
