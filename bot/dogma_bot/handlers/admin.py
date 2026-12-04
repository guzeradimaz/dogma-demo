"""Администратор: клиенты на сегодня/завтра, «Сообщить всем на сегодня» по шаблонам, журнал рассылок."""
from __future__ import annotations

from aiogram import Bot, F, Router
from aiogram.filters import BaseFilter, Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message, TelegramObject

from .. import keyboards as kb
from .. import ops, texts
from ..config import Config
from ..db import Repo
from ..states import Admin

router = Router(name="admin")


class IsAdmin(BaseFilter):
    async def __call__(self, event: TelegramObject, cfg: Config) -> bool:
        u = getattr(event, "from_user", None)
        return bool(u and cfg.is_admin(u.id))


router.message.filter(IsAdmin())
router.callback_query.filter(IsAdmin())


def _sends_today(cfg: Config, repo: Repo) -> int:
    return repo.db.execute("SELECT COUNT(*) FROM sends WHERE day=?", (cfg.today().isoformat(),)).fetchone()[0]


async def _home(msg: Message, cfg: Config, repo: Repo):
    today, tomorrow = repo.appts(cfg.today()), repo.appts(cfg.day("tomorrow"))
    await msg.answer(texts.admin_home(cfg, today, tomorrow, _sends_today(cfg, repo)), reply_markup=kb.admin_kb(cfg, len(today)))


@router.message(Command("admin"))
async def admin_home(m: Message, cfg: Config, repo: Repo, state: FSMContext):
    await state.clear()
    await _home(m, cfg, repo)


@router.callback_query(F.data == "ah")
async def admin_home_cb(c: CallbackQuery, cfg: Config, repo: Repo, state: FSMContext):
    await state.clear()
    await c.answer()
    await _home(c.message, cfg, repo)


# --- клиенты на день ---
@router.message(Command("today"))
async def today_cmd(m: Message, cfg: Config, repo: Repo):
    await m.answer(texts.appts_list(cfg, cfg.today(), repo.appts(cfg.today())), reply_markup=kb.back_admin_kb())


@router.callback_query(F.data.startswith("ap:"))
async def appts_list(c: CallbackQuery, cfg: Config, repo: Repo):
    day = cfg.day(c.data[3:])
    await c.answer()
    await c.message.answer(texts.appts_list(cfg, day, repo.appts(day)), reply_markup=kb.back_admin_kb())


@router.callback_query(F.data.startswith("aa:"))
async def add_start(c: CallbackQuery, cfg: Config, state: FSMContext):
    which = "tomorrow" if c.data[3:] == "tomorrow" else "today"
    await c.answer()
    await state.set_state(Admin.add)
    await state.update_data(day=which)
    await c.message.answer(texts.add_help(cfg, "сегодня" if which == "today" else "завтра"), reply_markup=kb.back_admin_kb())


@router.message(StateFilter(Admin.add), F.text & ~F.text.startswith("/"))
async def add_lines(m: Message, cfg: Config, repo: Repo, state: FSMContext):
    data = await state.get_data()
    await state.clear()
    day = cfg.day(data.get("day", "today"))
    ok, bad = ops.parse_lines(cfg, m.text)
    added = [repo.add_appt(day, p.time, p.name, p.phone, p.master, p.service) for p in ok]
    await m.answer(texts.added(cfg, added, bad) + "\n\n" + texts.appts_list(cfg, day, repo.appts(day)),
                   reply_markup=kb.back_admin_kb())


# --- «Сообщить всем на сегодня» ---
@router.message(Command("notify"))
@router.callback_query(F.data == "nt")
async def notify_menu(event, cfg: Config, repo: Repo):
    if isinstance(event, CallbackQuery):
        await event.answer()
        event = event.message
    if not repo.appts(cfg.today()):
        await event.answer("На сегодня клиентов нет. Сначала «➕ На сегодня».", reply_markup=kb.admin_kb(cfg, 0))
        return
    await event.answer("Что сообщить клиентам на сегодня?", reply_markup=kb.templates_kb(cfg))


@router.callback_query(F.data.startswith("nt:"))
async def notify_template(c: CallbackQuery, cfg: Config, repo: Repo):
    tid = c.data[3:]
    await c.answer()
    t = cfg.templates.get(tid)
    if not t:
        return
    if t.get("per_master"):
        counts = ops.master_counts(cfg, repo)
        await c.message.answer("Какой мастер?", reply_markup=kb.masters_kb(cfg, tid, counts))
        return
    appts = ops.recipients(cfg, repo, tid, None)
    await c.message.answer(texts.preview(cfg, tid, None, appts), reply_markup=kb.confirm_kb(tid, None))


@router.callback_query(F.data.startswith("nm:"))
async def notify_master(c: CallbackQuery, cfg: Config, repo: Repo):
    _, tid, mid = c.data.split(":")
    await c.answer()
    if tid not in cfg.templates or mid not in cfg.masters:
        return
    appts = ops.recipients(cfg, repo, tid, mid)
    await c.message.answer(texts.preview(cfg, tid, mid, appts), reply_markup=kb.confirm_kb(tid, mid))


@router.callback_query(F.data.startswith("ns:"))
async def notify_send(c: CallbackQuery, bot: Bot, cfg: Config, repo: Repo):
    _, tid, mid = c.data.split(":")
    master = None if mid == "-" else mid
    await c.answer()
    if tid not in cfg.templates:
        return
    try:
        await c.message.edit_reply_markup(reply_markup=None)  # от двойного нажатия
    except Exception:  # noqa: BLE001
        pass
    _, report = await ops.broadcast(bot, cfg, repo, tid, master, c.from_user.id)
    await c.message.answer(report, reply_markup=kb.back_admin_kb())


# --- журнал ---
@router.message(Command("log"))
@router.callback_query(F.data == "lg")
async def send_log(event, cfg: Config, repo: Repo):
    if isinstance(event, CallbackQuery):
        await event.answer()
        event = event.message
    rows = repo.recent_sends()
    if not rows:
        await event.answer("Рассылок пока не было.", reply_markup=kb.back_admin_kb())
        return
    lines = [texts.log_line(cfg, s, repo.deliveries(s["id"])) for s in rows]
    await event.answer("<b>Журнал рассылок</b>\n" + "\n".join(lines), reply_markup=kb.back_admin_kb())
