"""Калькулятор окрашивания. Те же правила - в public/shared/pricing.js (сайт и эмуляторы);
tests/test_js_pricing.py сверяет обе реализации.

Цена = база техники по длине × коэффициент густоты (для техник с "density": true),
обе границы округляются до 5 BYN, плюс доп. услуги (уход, тонирование) по длине.

Выбор кодируется в строку для deep link бота и ссылки с сайта: c_<длина>_<густота>_<техника>[_<доп>...]
(только [a-z_], до 64 символов - лимит параметра /start в Telegram).
"""
from __future__ import annotations

import math


def round5(x: float) -> int:
    return int(math.floor(x / 5 + 0.5) * 5)


def _by_id(items: list[dict], i: str) -> dict | None:
    return next((x for x in items if x["id"] == i), None)


def quote(raw: dict, length: str, density: str, technique: str, extras: list[str] | tuple = ()) -> dict:
    t = _by_id(raw["techniques"], technique)
    d = _by_id(raw["densities"], density)
    k = d["k"] if t.get("density") else 1.0
    lo, hi = t["price"][length]
    lo, hi = round5(lo * k), round5(hi * k)
    lines = [{"label": t["name"], "min": lo, "max": hi}]
    used = []
    for eid in extras:
        e = _by_id(raw["extras"], eid)
        if not e or eid in used:
            continue
        used.append(eid)
        a, z = e["price"][length]
        lines.append({"label": e["name"], "min": a, "max": z})
        lo += a
        hi += z
    return {"length": length, "density": density, "technique": technique, "extras": used, "k": k,
            "min": lo, "max": hi, "lines": lines, "includes": list(t["includes"])}


def encode(length: str, density: str, technique: str, extras: list[str] | tuple = ()) -> str:
    return "_".join(["c", length, density, technique, *extras])


def decode(raw: dict, payload: str | None) -> dict | None:
    """Строка из deep link -> {length, density, technique, extras} или None, если строка битая."""
    parts = (payload or "").strip().split("_")
    if len(parts) < 4 or parts[0] != "c":
        return None
    _, length, density, technique, *extras = parts
    if not (_by_id(raw["lengths"], length) and _by_id(raw["densities"], density) and _by_id(raw["techniques"], technique)):
        return None
    ex = []
    for e in extras:
        if _by_id(raw["extras"], e) and e not in ex:
            ex.append(e)
    return {"length": length, "density": density, "technique": technique, "extras": ex}


def fmt_range(lo: int, hi: int, cur: str = "BYN") -> str:
    return f"{lo} {cur}" if lo == hi else f"от {lo} до {hi} {cur}"
