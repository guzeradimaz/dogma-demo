from dogma_bot import pricing


def test_quote_complex_blades_with_care(raw):
    q = pricing.quote(raw, "blades", "normal", "complex", ["care"])
    assert (q["min"], q["max"]) == (280, 395)
    assert [x["label"] for x in q["lines"]] == ["Сложное", "Уход"]
    assert q["includes"] and q["k"] == 1.0


def test_density_multiplies_and_rounds(raw):
    q = pricing.quote(raw, "shoulders", "thick", "highlights")
    assert (q["min"], q["max"]) == (145, 190)  # 120*1.2=144 -> 145, 160*1.2=192 -> 190
    q = pricing.quote(raw, "shoulders", "thin", "one")
    assert (q["min"], q["max"]) == (80, 110)   # 81 -> 80, 108 -> 110


def test_roots_ignore_density(raw):
    a = pricing.quote(raw, "below", "thin", "roots")
    b = pricing.quote(raw, "below", "thick", "roots")
    assert (a["min"], a["max"]) == (b["min"], b["max"]) == (70, 85)


def test_extras_not_multiplied_and_deduplicated(raw):
    q = pricing.quote(raw, "short", "thick", "one", ["toning", "toning", "nope"])
    assert q["extras"] == ["toning"]
    assert (q["min"], q["max"]) == (85 + 30, 110 + 40)


def test_payload_roundtrip(raw):
    p = pricing.encode("below", "thick", "complex", ["care", "toning"])
    assert p == "c_below_thick_complex_care_toning" and len(p) <= 64
    assert pricing.decode(raw, p) == {"length": "below", "density": "thick", "technique": "complex", "extras": ["care", "toning"]}
    assert pricing.decode(raw, "c_blades_normal") is None
    assert pricing.decode(raw, "c_long_normal_one") is None
    assert pricing.decode(raw, None) is None
    assert pricing.decode(raw, "c_short_normal_one_zzz")["extras"] == []


def test_fmt_range():
    assert pricing.fmt_range(280, 395) == "от 280 до 395 BYN"
    assert pricing.fmt_range(20, 20) == "20 BYN"


def test_all_prices_sane(raw):
    for t in raw["techniques"]:
        for L in raw["lengths"]:
            for d in raw["densities"]:
                q = pricing.quote(raw, L["id"], d["id"], t["id"], [e["id"] for e in raw["extras"]])
                assert 0 < q["min"] <= q["max"]
