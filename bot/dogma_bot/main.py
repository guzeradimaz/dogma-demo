"""Точка входа: Telegram-бот (long polling) + HTTP API + напоминания накануне в одном процессе.

  python -m dogma_bot.main           # запуск
  python -m dogma_bot.main --check   # сухой прогон без токена: конфиг, цены, БД, диспетчер, API
"""
from __future__ import annotations

import asyncio
import logging
import sys
import tempfile

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand

from . import ops, pricing
from .api import create_app
from .config import Config, load_config
from .db import Repo
from .handlers import admin, client, demo

log = logging.getLogger("dogma")


def build_dispatcher(cfg: Config, repo: Repo) -> Dispatcher:
    dp = Dispatcher(storage=MemoryStorage())
    dp["cfg"] = cfg
    dp["repo"] = repo
    routers = (demo.router, admin.router, client.router)
    for r in routers:  # роутеры модульные: при повторной сборке (--check, тесты) отцепляем от прошлого диспетчера
        r._parent_router = None
    dp.include_routers(*routers)
    return dp


async def set_commands(bot: Bot, cfg: Config) -> None:
    cmds = [BotCommand(command="start", description="Главное меню"),
            BotCommand(command="calc", description="Рассчитать окрашивание")]
    if cfg.demo_mode:
        cmds += [BotCommand(command="demo_admin", description="Демо: режим администратора"),
                 BotCommand(command="demo_today", description="Демо: 6 тестовых клиентов на сегодня"),
                 BotCommand(command="demo_remind", description="Демо: напоминание накануне сейчас"),
                 BotCommand(command="demo_reset", description="Демо: сбросить мои данные")]
    await bot.set_my_commands(cmds)


def check() -> int:
    cfg = load_config()
    raw = cfg.raw
    for t in raw["techniques"]:
        assert set(t["price"]) == set(cfg.lengths), t["id"]
        assert all(lo <= hi for lo, hi in t["price"].values()), t["id"]
    for e in raw["extras"]:
        assert set(e["price"]) == set(cfg.lengths), e["id"]
    for t in raw["notify"]["templates"]:
        assert t["replies"] and all(r["id"] in raw["notify"]["reply_ack"] for r in t["replies"]), t["id"]
    assert {c["master"] for c in raw["demo"]["clients"]} <= set(cfg.masters)
    with tempfile.TemporaryDirectory() as tmp:
        repo = Repo(cfg, f"{tmp}/check.db")
        build_dispatcher(cfg, repo)
        create_app(cfg)
        p = pricing.encode("blades", "normal", "complex", ["care"])
        sel = pricing.decode(raw, p)
        q = pricing.quote(raw, **sel)
        parsed, bad = ops.parse_lines(cfg, "10:00 Ольга +375291112233 колорист корни")
        assert len(parsed) == 1 and not bad and parsed[0].master == "m1", (parsed, bad)
        print(f"OK: techniques={len(raw['techniques'])} lengths={len(raw['lengths'])} "
              f"blades+complex+care={pricing.fmt_range(q['min'], q['max'])} payload={p} "
              f"templates={len(raw['notify']['templates'])} booking={cfg.booking_url} demo_mode={cfg.demo_mode} "
              f"admins={len(cfg.admin_ids)} token={'set' if cfg.token else 'missing'} http={cfg.http_host}:{cfg.http_port}")
    return 0


async def run() -> None:
    from aiohttp import web

    from .scheduler import reminders_loop

    cfg = load_config()
    if not cfg.token:
        sys.exit("BOT_TOKEN не задан. Скопируйте .env.example в .env и вставьте токен от @BotFather.")
    repo = Repo(cfg)
    bot = Bot(cfg.token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = build_dispatcher(cfg, repo)
    await set_commands(bot, cfg)
    runner = web.AppRunner(create_app(cfg))
    await runner.setup()
    await web.TCPSite(runner, cfg.http_host, cfg.http_port).start()
    loop = asyncio.create_task(reminders_loop(bot, cfg, repo))
    try:
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        loop.cancel()
        await runner.cleanup()
        await bot.session.close()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if "--check" in sys.argv:
        sys.exit(check())
    asyncio.run(run())


if __name__ == "__main__":
    main()
