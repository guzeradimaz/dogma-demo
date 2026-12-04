"""Собирает public/data/data.js (сайт-калькулятор и эмуляторы) из bot/config.json.

  python -m dogma_bot.sync_public
"""
from __future__ import annotations

import json

from .config import BOT_DIR, DEFAULT_CONFIG

TARGET = BOT_DIR.parent / "public" / "data" / "data.js"


def render() -> str:
    cfg = json.loads(DEFAULT_CONFIG.read_text(encoding="utf-8"))
    body = json.dumps(cfg, ensure_ascii=False, indent=1)
    return ("/* Сгенерировано из bot/config.json: python -m dogma_bot.sync_public. Не править руками. */\n"
            f"window.DG = {body};\n")


def main() -> None:
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    TARGET.write_text(render(), encoding="utf-8")
    print(f"written -> {TARGET}")


if __name__ == "__main__":
    main()
