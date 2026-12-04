/* ДОГМА: калькулятор окрашивания, те же правила, что bot/dogma_bot/pricing.py
   (сверяет bot/tests/test_js_pricing.py). Нужен data/data.js (window.DG = config.json). */
(function (root) {
  'use strict';
  const round5 = x => Math.floor(x / 5 + 0.5) * 5;
  const byId = (items, id) => items.find(x => x.id === id) || null;

  function quote(raw, length, density, technique, extras){
    const t = byId(raw.techniques, technique);
    const d = byId(raw.densities, density);
    const k = t.density ? d.k : 1.0;
    let [lo, hi] = t.price[length];
    lo = round5(lo * k); hi = round5(hi * k);
    const lines = [{label: t.name, min: lo, max: hi}], used = [];
    (extras || []).forEach(id => {
      const e = byId(raw.extras, id); if (!e || used.includes(id)) return;
      used.push(id);
      const [a, z] = e.price[length];
      lines.push({label: e.name, min: a, max: z}); lo += a; hi += z;
    });
    return {length, density, technique, extras: used, k, min: lo, max: hi, lines, includes: t.includes.slice()};
  }
  const encode = (length, density, technique, extras) => ['c', length, density, technique].concat(extras || []).join('_');
  function decode(raw, payload){
    const p = String(payload || '').trim().split('_');
    if (p.length < 4 || p[0] !== 'c') return null;
    const [, length, density, technique, ...rest] = p;
    if (!(byId(raw.lengths, length) && byId(raw.densities, density) && byId(raw.techniques, technique))) return null;
    const extras = [];
    rest.forEach(e => { if (byId(raw.extras, e) && !extras.includes(e)) extras.push(e); });
    return {length, density, technique, extras};
  }
  const fmtRange = (lo, hi, cur) => (lo === hi ? lo + ' ' : 'от ' + lo + ' до ' + hi + ' ') + (cur || 'BYN');

  const api = {round5, quote, encode, decode, fmtRange};
  root.DGPrice = api;
  if (typeof module !== 'undefined') module.exports = api;
})(typeof window !== 'undefined' ? window : globalThis);
