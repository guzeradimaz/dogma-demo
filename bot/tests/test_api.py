from aiohttp.test_utils import TestClient, TestServer

from dogma_bot.api import create_app


async def test_api(cfg):
    async with TestClient(TestServer(create_app(cfg))) as c:
        r = await c.get("/api/health")
        assert (await r.json())["ok"] is True
        r = await c.get("/api/quote", params={"length": "blades", "technique": "complex", "extras": "care"})
        d = await r.json()
        assert d["text"] == "от 280 до 395 BYN" and d["booking_url"] == "https://dikidi.ru/1424642"
        assert d["payload"] == "c_blades_normal_complex_care"
        r = await c.get("/api/quote", params={"p": "c_below_thick_one"})
        assert (await r.json())["min"] == 170
        r = await c.get("/api/quote", params={"length": "nope", "technique": "one"})
        assert r.status == 400
