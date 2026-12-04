"""Сценарии через dispatcher с фейковой сессией: ни одного запроса в Telegram."""
import datetime as dt

from aiogram.methods import EditMessageText, SendMessage

from dogma_bot import ops, scheduler

from .conftest import ADMIN, CLIENT, NOW, OTHER, cb, contact, msg

DIKIDI = "https://dikidi.ru/1424642"


def urls(s, uid):
    return [b.url for b in s.buttons(uid) if b.url]


def cbs(s, uid):
    return [b.callback_data for b in s.buttons(uid) if b.callback_data]


async def test_start_menu(env):
    dp, bot, s = env
    await dp.feed_update(bot, msg(CLIENT, "/start"))
    assert "ДОГМА" in s.last_text(CLIENT)
    assert DIKIDI in urls(s, CLIENT) and "calc" in cbs(s, CLIENT)


async def test_calculator_flow(env, repo):
    dp, bot, s = env
    await dp.feed_update(bot, cb(CLIENT, "calc"))
    assert "длина" in s.last_text(CLIENT)
    assert cbs(s, CLIENT) == ["cl:short", "cl:shoulders", "cl:blades", "cl:below"]
    await dp.feed_update(bot, cb(CLIENT, "cl:blades"))
    assert "лопаток" in s.last_text(CLIENT)
    await dp.feed_update(bot, cb(CLIENT, "cd:blades:normal"))
    labels = [b.text for b in s.buttons(CLIENT)]
    assert "Сложное · от 250" in labels
    await dp.feed_update(bot, cb(CLIENT, "ct:c_blades_normal_complex_care"))
    t = s.last_text(CLIENT)
    assert "от 280 до 395 BYN" in t and "Уход" in t and "Что входит" in t and "мастер согласует" in t
    assert DIKIDI in urls(s, CLIENT)
    assert "cm:c_blades_normal_complex_care" in cbs(s, CLIENT)
    assert "ct:c_blades_normal_complex" in cbs(s, CLIENT)               # снять «уход»
    assert "ct:c_blades_normal_complex_care_toning" in cbs(s, CLIENT)   # добавить тонирование
    assert repo.estimates_count() == 1


async def test_toggle_extra_edits_same_message(env):
    dp, bot, s = env
    from aiogram.types import CallbackQuery, Chat, Message, Update

    from .conftest import user
    m = Message(message_id=7, date=dt.datetime.now(), chat=Chat(id=CLIENT, type="private"),
                text="🎨 Сложное · до лопаток · средние\nот 250 до 350 BYN (примерно)")
    upd = Update(update_id=3, callback_query=CallbackQuery(id="c", from_user=user(CLIENT), chat_instance="i",
                                                           data="ct:c_blades_normal_complex_toning", message=m))
    await dp.feed_update(bot, upd)
    ed = [c for c in s.calls if isinstance(c, EditMessageText)]
    assert ed and "от 300 до 415 BYN" in ed[-1].text


async def test_deep_link_from_site(env):
    dp, bot, s = env
    await dp.feed_update(bot, msg(CLIENT, "/start c_below_thick_one_toning"))
    t = s.last_text(CLIENT)
    assert "Однотон" in t and "от 230 до 310 BYN" in t   # 168->170, 228->230; +60-80


async def test_send_to_master_asks_phone_then_forwards(env, repo):
    dp, bot, s = env
    await dp.feed_update(bot, msg(CLIENT, "/start"))
    await dp.feed_update(bot, cb(CLIENT, "cm:c_blades_normal_complex_care"))
    assert "отправьте номер" in s.last_text(CLIENT)
    await dp.feed_update(bot, contact(CLIENT, "+375 29 000-00-01"))
    texts_ = [m.text for m in s.sent(CLIENT)]
    assert any("Отправили мастеру" in t for t in texts_)
    a = s.last_text(ADMIN)
    assert "Расчёт от клиента" in a and "от 280 до 395" in a and "+375 29 000-00-01" in a
    assert repo.client(CLIENT)["phone"] == "+375 29 000-00-01"
    # второй раз - без вопроса о телефоне
    n = len(s.sent(ADMIN))
    await dp.feed_update(bot, cb(CLIENT, "cm:c_short_normal_roots"))
    assert len(s.sent(ADMIN)) == n + 1 and "Отправили мастеру" in s.last_text(CLIENT)


def test_parse_lines(cfg):
    ok, bad = ops.parse_lines(cfg, "10:00 Ольга +375291112233 колорист корни\n"
                                   "9.30 Иван Петров барбер стрижка\n"
                                   "непонятно что\n"
                                   "17:00 Марина 80296665520 маникюр гель-лак")
    assert bad == ["непонятно что"]
    assert [(p.time, p.name, p.phone, p.master, p.service) for p in ok] == [
        ("10:00", "Ольга", "+375291112233", "m1", "корни"),
        ("09:30", "Иван", "", "m2", "Петров стрижка"),
        ("17:00", "Марина", "80296665520", "m3", "гель-лак"),
    ]


async def test_admin_adds_clients_and_links_by_phone(env, repo, cfg):
    dp, bot, s = env
    await dp.feed_update(bot, msg(CLIENT, "/start"))
    await dp.feed_update(bot, cb(CLIENT, "ph"))
    await dp.feed_update(bot, contact(CLIENT, "+375291112233"))
    await dp.feed_update(bot, cb(ADMIN, "aa:today"))
    assert "по одному в строке" in s.last_text(ADMIN)
    await dp.feed_update(bot, msg(ADMIN, "10:00 Ольга 80291112233 колорист корни\n12:00 Анна +375440000000 маникюр"))
    t = s.last_text(ADMIN)
    assert "Добавлено: 2" in t and "✅ 10:00 Ольга" in t and "📞 12:00 Анна" in t
    assert repo.appts(cfg.today())[0].tg_id == CLIENT


async def test_non_admin_cannot_notify(env, repo, cfg):
    dp, bot, s = env
    await dp.feed_update(bot, cb(OTHER, "ns:cash:-"))
    assert not s.sent(OTHER) and repo.recent_sends() == []


async def _demo_day(dp, bot):
    await dp.feed_update(bot, msg(ADMIN, "/demo_today"))


async def test_cash_broadcast_and_reply(env, repo):
    dp, bot, s = env
    await _demo_day(dp, bot)
    await dp.feed_update(bot, msg(ADMIN, "/admin"))
    assert "Сегодня клиентов: <b>6</b>" in s.last_text(ADMIN)
    await dp.feed_update(bot, cb(ADMIN, "nt"))
    assert "nt:cash" in cbs(s, ADMIN)
    await dp.feed_update(bot, cb(ADMIN, "nt:cash"))
    assert "Получат в Telegram: <b>6</b> из 6" in s.last_text(ADMIN)
    await dp.feed_update(bot, cb(ADMIN, "ns:cash:-"))
    sent = [m for m in s.sent(ADMIN) if isinstance(m, SendMessage)]
    client_msg = next(m for m in sent if m.text.startswith("Здравствуйте") and "терминал" in m.text)
    assert [b.text for row in client_msg.reply_markup.inline_keyboard for b in row] == ["👍 Понятно", "🔁 Перенести"]
    assert "Отправлено: <b>6</b> (демо-клиентам: 5)" in s.last_text(ADMIN)
    did = int(client_msg.reply_markup.inline_keyboard[0][1].callback_data.split(":")[1])
    await dp.feed_update(bot, cb(ADMIN, f"rp:{did}:move"))
    texts_ = [m.text for m in s.sent(ADMIN)][-2:]
    assert any("🔔 Клиентка 1 (тест) (10:00): <b>🔁 Перенести</b>" in t for t in texts_)
    assert DIKIDI in urls(s, ADMIN)  # клиенту - кнопка dikidi для переноса
    # повторное нажатие не дублирует уведомление
    n = len(s.sent(ADMIN))
    await dp.feed_update(bot, cb(ADMIN, f"rp:{did}:ok"))
    assert len(s.sent(ADMIN)) == n + 1 and "уже передан" in s.last_text(ADMIN)
    await dp.feed_update(bot, cb(ADMIN, "lg"))
    assert "Только наличными / переводом · 6/6 доставлено · ответов 1" in s.last_text(ADMIN)


async def test_sick_master_only_his_clients(env):
    dp, bot, s = env
    await _demo_day(dp, bot)
    await dp.feed_update(bot, cb(ADMIN, "nt:sick"))
    labels = [b.text for b in s.buttons(ADMIN)]
    assert "Мастер-колорист · 3 кл." in labels and "Барбер · 2 кл." in labels
    await dp.feed_update(bot, cb(ADMIN, "nm:sick:m1"))
    assert "Получат в Telegram: <b>3</b> из 3" in s.last_text(ADMIN)
    await dp.feed_update(bot, cb(ADMIN, "ns:sick:m1"))
    m = next(x for x in s.sent(ADMIN) if (x.text or "").startswith("Здравствуйте"))
    assert "Мастер-колорист сегодня заболел(а). Ваша запись на 10:00" in m.text
    assert [r[0].text for r in m.reply_markup.inline_keyboard] == ["🔁 Перенести", "👤 Другой мастер", "✖️ Отменить"]


async def test_someone_not_in_bot_gets_call_list(env, repo, cfg):
    dp, bot, s = env
    repo.add_appt(cfg.today(), "14:00", "Вера", "+375290009999", "m2", "стрижка")
    await dp.feed_update(bot, cb(ADMIN, "nt:late"))
    await dp.feed_update(bot, cb(ADMIN, "nm:late:m2"))
    assert "Позвонить: Вера 14:00 +375290009999" in s.last_text(ADMIN)
    await dp.feed_update(bot, cb(ADMIN, "ns:late:m2"))
    assert "📞 Позвонить: Вера" in s.last_text(ADMIN)


async def test_day_before_reminder(env, repo, cfg):
    dp, bot, s = env
    tomorrow = cfg.today() + dt.timedelta(days=1)
    repo.touch_client(CLIENT, "U", "u")
    repo.set_phone(CLIENT, "+375291112233")
    repo.add_appt(tomorrow, "11:00", "Ольга", "+375291112233", "m1", "корни")
    cfg.now = lambda: NOW.replace(hour=10)
    assert await scheduler.tick(bot, cfg, repo) == 0       # до 18:00 не шлём
    cfg.now = lambda: NOW.replace(hour=18, minute=5)
    assert await scheduler.tick(bot, cfg, repo) == 1
    t = s.last_text(CLIENT)
    assert "завтра в 11:00" in t and "Партизанский пр-т 41" in t and "Банковская карта, наличные" in t
    assert DIKIDI in urls(s, CLIENT)
    assert await scheduler.tick(bot, cfg, repo) == 0       # не дублируем


async def test_demo_admin_and_reset(env, repo, cfg):
    dp, bot, s = env
    await dp.feed_update(bot, msg(OTHER, "/demo_admin"))
    assert OTHER in cfg.admin_ids
    await dp.feed_update(bot, msg(OTHER, "/demo_today"))
    await dp.feed_update(bot, msg(OTHER, "/demo_remind"))
    assert "завтра в 10:00" in s.last_text(OTHER)
    await dp.feed_update(bot, msg(OTHER, "/demo_reset"))
    assert repo.appts(cfg.today()) == []
    await dp.feed_update(bot, msg(OTHER, "/demo_admin"))
    assert OTHER not in cfg.admin_ids
