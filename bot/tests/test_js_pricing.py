"""Калькулятор на сайте (public/shared/pricing.js) считает так же, как бот (pricing.py), из одного config.json."""
import json
import shutil
import subprocess

import pytest

from dogma_bot import pricing

from .conftest import BOT

JS = BOT.parent / "public" / "shared" / "pricing.js"
PAYLOADS = ["c_blades_normal_complex_care", "c_below_thick_one_toning_care", "c_short_thin_roots", "c_x_normal_one",
            "c_blades_normal", "", "c_short_normal_one_toning_toning_zzz"]


@pytest.mark.skipif(not shutil.which("node"), reason="node не установлен")
def test_js_matches_python(raw):
    ex_sets = [[], ["care"], ["toning"], ["care", "toning"]]
    cases = [(L["id"], d["id"], t["id"], e) for L in raw["lengths"] for d in raw["densities"]
             for t in raw["techniques"] for e in ex_sets]
    script = f"""
const P = require({json.dumps(str(JS))});
const raw = {json.dumps(raw, ensure_ascii=False)};
const cases = {json.dumps(cases)};
const payloads = {json.dumps(PAYLOADS)};
console.log(JSON.stringify({{
  q: cases.map(([l, d, t, e]) => {{ const r = P.quote(raw, l, d, t, e); return [r.min, r.max, r.k, r.lines, r.includes, P.encode(l, d, t, e), P.fmtRange(r.min, r.max)]; }}),
  p: payloads.map(p => P.decode(raw, p))
}}));
"""
    out = json.loads(subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout)
    py = []
    for L, d, t, e in cases:
        r = pricing.quote(raw, L, d, t, e)
        py.append([r["min"], r["max"], r["k"], r["lines"], r["includes"], pricing.encode(L, d, t, e), pricing.fmt_range(r["min"], r["max"])])
    assert out["q"] == py
    assert out["p"] == [pricing.decode(raw, p) for p in PAYLOADS]


def test_public_data_in_sync():
    from dogma_bot.sync_public import render
    assert (BOT.parent / "public" / "data" / "data.js").read_text(encoding="utf-8") == render(), \
        "public/data/data.js устарел: python -m dogma_bot.sync_public"
