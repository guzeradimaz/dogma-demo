"""Демо-команды (только DEMO_MODE=1): стать администратором, 6 тестовых клиентов на сегодня, напоминание сейчас, сброс."""
from __future__ import annotations

from aiogram import Bot, Router
from aiogram.filters import BaseFilter, Command
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, ReplyKeyboardRemove, TelegramObject

from .. import ops
from ..config import Config
from ..db import Repo

router = Router(name="demo")


class DemoOnly(BaseFilter):
    async def __call__(self, event: TelegramObject, cfg: Config) -> bool:
        return cfg.demo_mode


router.message.filter(DemoOnly())


@router.message(Command("demo_admin"))
async def demo_admin(m: Message, cfg: Config, state: FSMContext):
    await state.clear()
    uid = m.from_user.id
    if uid in cfg.admin_ids:
        cfg.admin_ids.discard(uid)
        await m.answer("Демо: админ-режим выключен. Вы снова клиент. /start")
    else:
        cfg.admin_ids.add(uid)
        await m.answer("Демо: вы администратор. Расчёты клиентов и ответы на рассылки придут сюда.\n"
                       "/demo_today - 6 тестовых клиентов на сегодня (первый - вы), /admin - меню.\n"
                       "Повторите /demo_admin, чтобы выйти.")


@router.message(Command("demo_today"))
async def demo_today(m: Message, cfg: Config, repo: Repo):
    """Первый тестовый клиент привязан к вам: сообщения рассылки придут в этот же чат."""
    day = cfg.today()
    repo.db.execute("DELETE FROM appts WHERE day=? AND demo=1", (day.isoformat(),))
    repo.db.commit()
    for i, c in enumerate(cfg.raw["demo"]["clients"]):
        repo.add_appt(day, c["time"], c["name"], c["phone"], c["master"], c["service"],
                      tg_id=m.from_user.id if i == 0 else None, demo=True)
    await m.answer("Демо: на сегодня 6 тестовых клиентов, первый (10:00) - это вы.\n"
                   "/admin → «📣 Сообщить всем на сегодня».")


@router.message(Command("demo_remind"))
async def demo_remind(m: Message, bot: Bot, cfg: Config, repo: Repo):
    """Напоминание «накануне» прямо сейчас - по вашим записям на сегодня."""
    n = await ops.send_reminders(bot, cfg, repo, day=cfg.today(), only=m.from_user.id)
    if not n:
        await m.answer("Демо: напоминать нечего. Сначала /demo_today (нужен /demo_admin).")


@router.message(Command("demo_reset"))
async def demo_reset(m: Message, repo: Repo, state: FSMContext):
    await state.clear()
    repo.reset_user(m.from_user.id)
    await m.answer("Демо: ваши расчёты, телефон и тестовые клиенты удалены. /start - начать заново.",
                   reply_markup=ReplyKeyboardRemove())
