"""Загрузка config.json (цены окрашивания, шаблоны оповещений, оплата - один файл для сайта и бота) и .env."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

BOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = BOT_DIR / "config.json"


def _load_dotenv() -> None:
    try:
        from dotenv import load_dotenv
    except ImportError:  # pragma: no cover
        return
    load_dotenv(BOT_DIR / ".env")


def _ids(s: str) -> set[int]:
    return {int(x) for x in s.replace(" ", "").split(",") if x}


@dataclass
class Config:
    raw: dict
    tz: ZoneInfo
    token: str = ""
    admin_ids: set[int] = field(default_factory=set)
    demo_mode: bool = True
    db_path: str = str(BOT_DIR / "data" / "dogma.db")
    http_host: str = "127.0.0.1"
    http_port: int = 8830

    # --- данные из config.json ---
    @property
    def business(self) -> dict:
        return self.raw["business"]

    @property
    def booking_url(self) -> str:
        return self.raw["booking"]["url"]

    @property
    def calculator_url(self) -> str:
        return self.raw["links"]["calculator"]

    @property
    def lengths(self) -> dict[str, dict]:
        return {x["id"]: x for x in self.raw["lengths"]}

    @property
    def densities(self) -> dict[str, dict]:
        return {x["id"]: x for x in self.raw["densities"]}

    @property
    def techniques(self) -> dict[str, dict]:
        return {x["id"]: x for x in self.raw["techniques"]}

    @property
    def extras(self) -> dict[str, dict]:
        return {x["id"]: x for x in self.raw["extras"]}

    @property
    def masters(self) -> dict[str, dict]:
        return {x["id"]: x for x in self.raw["masters"]}

    @property
    def templates(self) -> dict[str, dict]:
        return {x["id"]: x for x in self.raw["notify"]["templates"]}

    @property
    def payment_text(self) -> str:
        return ", ".join(self.raw["payment"]["methods"]).lower().capitalize()

    def now(self) -> datetime:
        """Местное время без tzinfo (все даты в БД - местные)."""
        return datetime.now(self.tz).replace(tzinfo=None, microsecond=0)

    def today(self) -> date:
        return self.now().date()

    def day(self, which: str) -> date:
        return self.today() + timedelta(days=1 if which == "tomorrow" else 0)

    def is_admin(self, uid: int) -> bool:
        return uid in self.admin_ids


def parse_config(raw: dict, **env) -> Config:
    return Config(raw=raw, tz=ZoneInfo(raw.get("timezone", "Europe/Minsk")), **env)


def load_config(path: str | Path | None = None) -> Config:
    _load_dotenv()
    path = Path(path or os.getenv("CONFIG_PATH") or DEFAULT_CONFIG)
    raw = json.loads(path.read_text(encoding="utf-8"))
    env = dict(
        token=os.getenv("BOT_TOKEN", ""),
        admin_ids=_ids(os.getenv("ADMIN_IDS", "")),
        demo_mode=os.getenv("DEMO_MODE", "1") == "1",
        http_host=os.getenv("HTTP_HOST", "127.0.0.1"),
        http_port=int(os.getenv("HTTP_PORT", "8830")),
    )
    if os.getenv("DB_PATH"):
        env["db_path"] = os.getenv("DB_PATH")
    return parse_config(raw, **env)
