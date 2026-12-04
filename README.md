# ДОГМА: proposal, coloring calculator and the "warn today's clients" bot

A commercial proposal with live demos, made for ДОГМА, a salon and barbershop in Minsk (41 Partizansky Ave, 4.5 on Google, 68 reviews). The salon books through dikidi and has no website of its own. Two real complaints from its reviews drive the demo: the final coloring price came as a surprise, and a client arrived to find the card terminal down without being warned. The demos are concepts. They were made without the business's involvement.

Live: https://guzerchuk.site/demo/dogma/

| Path | What it is |
| --- | --- |
| `public/index.html` | Commercial proposal (КП): pains, offer, embedded demos, price, timeline |
| `public/site/` | Site: men's and women's cuts, **coloring calculator** (length × density × technique + care/toning, a "from-to" price in BYN with what is included), manicure, master and work placeholders, payment methods, contacts. "Записаться" opens their dikidi; the site never books by itself |
| `public/bot/` | Web emulator of the Telegram bot with two views (client, admin), works without a token. "▶ Сценарий" plays the 2-minute demo script. `?p=c_blades_normal_complex_care` opens it on an estimate, like a deep link from the site |
| `public/insta/` | Instagram Direct emulator: "how much is coloring" gets a price table for the length, a calculator link and a dikidi button; anything unusual goes to the admin |
| `public/data/data.js` | Generated from `bot/config.json` (`python -m dogma_bot.sync_public`) |
| `public/shared/pricing.js` | Calculator and deep-link payload, the same rules as `bot/dogma_bot/pricing.py` (a test keeps them in sync) |
| `public/tokens.css` | Shared design tokens (graphite, bleach-blonde accent, Fira Sans Extra Condensed + Golos Text) |
| `public/img/` | Stock photos from Wikimedia Commons; see `img/CREDITS.txt` |
| `bot/` | The real Telegram bot: Python 3.11 + aiogram 3 + SQLite, HTTP API on port 8830, pytest suite with a fake Telegram session, Docker |
| `DEMO_SCRIPT.md` | 2-minute demo script and questions for the owner (Russian) |

## What the bot does

**Client** (`/start`, `/calc`):
- Coloring calculator in buttons: length → density → technique → estimate with care/toning toggles (the message is edited in place), a breakdown, "what is included" and the line "окончательная цена - до начала работы, мастер согласует с вами".
- "📤 Отправить мастеру": asks for the phone once, then sends the estimate to `ADMIN_IDS`. "🗓 Записаться в dikidi" is a plain link; the bot has no booking of its own.
- `/start c_<length>_<density>_<technique>[_<extra>...]` - the site's "Отправить мастеру" opens the bot straight on that estimate.
- Day-before reminder at 18:00 (`reminder.hour`) with the address and payment methods from `config.json`.
- Replies to salon broadcasts with buttons; "Перенести" also gets a dikidi button.

**Admin** (`ADMIN_IDS`, `/admin`):
- Today's / tomorrow's clients, one per line: `10:00 Ольга +375291112233 колорист корни`. Clients are matched to bot users by phone (last 9 digits); the rest are listed as "📞 позвонить".
- "📣 Сообщить всем на сегодня": templates from `config.json` - card terminal down (cash / transfer only), master 15 min late, master ill (client buttons "Перенести / Другой мастер / Отменить"). Per-master templates go only to that master's clients. Preview with recipient count before sending.
- Client answers come back to the admin; `/log` shows the send log (delivered, replies).

**Demo** (`DEMO_MODE=1`): `/demo_admin` - become admin (repeat to leave), `/demo_today` - 6 test clients for today, the first one is you, `/demo_remind` - the day-before reminder now, `/demo_reset` - delete your data.

## Where to change prices and texts

Everything lives in **one file, `bot/config.json`**: technique prices per length, density multipliers, extras, "what is included", the price note, other services, masters, notification templates and replies, payment methods, reminder text, the dikidi link. All numbers are placeholders, marked "примерно/демо". After editing:

```bash
cd bot && .venv/bin/python -m dogma_bot.sync_public   # rewrites public/data/data.js for the site and emulators
.venv/bin/python -m pytest -q                          # prices, payloads, JS/Python parity, bot flows
```

Price = technique base for the length × density multiplier (techniques with `"density": true`), each bound rounded to 5 BYN, plus extras for the length.

## Run

Pages (static, no build step):

```bash
cd public && python3 -m http.server 8080
```

Bot:

```bash
cd bot
python3.11 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
cp .env.example .env            # BOT_TOKEN from @BotFather, ADMIN_IDS
.venv/bin/python -m dogma_bot.main --check   # dry run without a token
.venv/bin/python -m dogma_bot.main
.venv/bin/python -m pytest -q   # fake Telegram session, no network
```

HTTP API (127.0.0.1:8830): `GET /api/health`, `GET /api/quote?length=blades&density=normal&technique=complex&extras=care` or `?p=<payload>` → `{"min":280,"max":395,"text":"от 280 до 395 BYN",...}`. It is the hook for a real Instagram Direct webhook (Meta Instagram Messaging API, `instagram_manage_messages`).

## Docker

```bash
cd bot && cp .env.example .env   # fill in the token and ids
docker compose up -d --build     # SQLite lives in the dogma-state volume, API on 127.0.0.1:8830
```

`config.json` is mounted read-only, so prices and templates change without a rebuild (`docker compose restart`).

## Deploying for the salon

1. Site: put `site/index.html` at the web root with `tokens.css`, `img/`, `data/`, `shared/` next to it and change `../` to `./`. Remove the "Демо-версия" ribbon and `noindex`, replace stock photos with their Instagram/Google works, set `BOT_URL` to `p => "https://t.me/<bot>?start=" + p`. Any static host works; register a `.by` domain and add it to Google Maps and Instagram.
2. Bot: a small VPS with Docker, `docker compose up -d`. Nginx `/api/` → `127.0.0.1:8830` only if the Direct webhook is used.
3. The demos here are deployed with `cd .. && ./deploy.sh dogma`. The bot is not deployed: it needs a token.

Author: Dmitry Guzerchuk, [guzerchuk.site](https://guzerchuk.site), [@guzerchuk](https://t.me/guzerchuk)
