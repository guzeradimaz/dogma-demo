"""Мини-HTTP API (aiohttp, порт 8830): здоровье и расчёт окрашивания - та же логика, что в калькуляторе.

Задел под Instagram Direct: обработчик вебхука Meta на «сколько стоит окрашивание» отвечает ссылкой
на калькулятор, а на конкретный вопрос («до лопаток, мелирование») - ценой из /api/quote. См. README.
"""
from __future__ import annotations

from aiohttp import web

from . import pricing
from .config import Config


def create_app(cfg: Config) -> web.Application:
    app = web.Application()

    async def health(_req):
        return web.json_response({"ok": True, "techniques": len(cfg.raw["techniques"]), "lengths": len(cfg.raw["lengths"])})

    async def quote(req: web.Request):
        q = req.query
        if q.get("p"):
            sel = pricing.decode(cfg.raw, q["p"])
        else:
            sel = pricing.decode(cfg.raw, pricing.encode(q.get("length", ""), q.get("density", "normal"),
                                                         q.get("technique", ""), [e for e in q.get("extras", "").split(",") if e]))
        if not sel:
            return web.json_response({"error": "unknown length/density/technique"}, status=400)
        res = pricing.quote(cfg.raw, **sel)
        res["text"] = pricing.fmt_range(res["min"], res["max"], cfg.raw["currency"])
        res["payload"] = pricing.encode(**sel)
        res["note"] = cfg.raw["price_note"]
        res["booking_url"] = cfg.booking_url
        res["calculator_url"] = cfg.calculator_url
        return web.json_response(res)

    app.router.add_get("/api/health", health)
    app.router.add_get("/api/quote", quote)
    return app
