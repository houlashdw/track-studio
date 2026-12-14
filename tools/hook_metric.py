#!/usr/bin/env python3
"""Hook-метрика мотива (без аудио: планировщик + партитура) для сравнения версий движка.
python3 tools/hook_metric.py [--root app_dir] [--n 30] [--json out.json]   (по умолчанию подсказки как в uniq_stats, сиды 2000+)
Метрики по линии лида (события E.inst с ld=1), одинаково для старой и новой версии:
  motif   — доля тактов трека, где такт лида «повторяется» (≥2 других похожих такта, сходство ≥ .75: ритм Жаккар + контур знаков интервалов)
  reps    — сколько тактов похожи на самый повторяемый такт (прототип; нужно ≥3)
  self    — среднее сходство совпавших тактов с прототипом (самоподобие)
  xsec    — в скольких типах секций (интро/куплет/хук/брейк/аутро) звучит такт, похожий на главный такт хука (хук-мотив «проходит» через трек)
  rangeP  — медиана диапазона лида в 4-тактовом окне хука (полутона) — размах самого мотива
  range   — диапазон лида в хуках, полутона (p5–p95)   sync — доля атак лида в хуке вне долей (шаг 1/16 % 4 ≠ 0)
  teaser  — в интро есть такт лида, похожий (≥ .6) на такт хука; ret — после брейка хук играет прототип
  fin     — последняя нота каждого хука на устойчивой ступени (тоника/терция/квинта тоники)
  call    — доля хук-тактов, где 808 играет в паузе лида (лид молчит в шагах ≥ 10, бас имеет ≥ 2 атаки там)"""
import sys, os, json, threading, http.server, functools
from playwright.sync_api import sync_playwright
a = sys.argv[1:]; arg = lambda k, d=None: a[a.index(k) + 1] if k in a else d
ROOT = arg('--root') or os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'); N = int(arg('--n', 30)); OUT = arg('--json')
PROMPTS = ['', 'dark trap', 'soft lofi piano', 'glitch bitcrush', 'distort rage', 'bright hyperpop', 'drill', 'jump fast', 'breakbeat', 'phonk', 'plugg', 'experimental weird', 'cinematic piano', 'dreamy']
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a, **k): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=ROOT)); threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f'http://127.0.0.1:{srv.server_port}/index.html'; LIB = f'http://127.0.0.1:{srv.server_port}/lib/'
JS = """async ([prompts, n]) => { const T = TSL; await T.libInit(); await T.smpInit(); const out = [];
 for (let i = 0; i < n; i++) { const pr = prompts[i % prompts.length], seed = 2000 + i * 31; const S = T.plan(T.parsePrompt(pr), seed, { pool: [], hist: [], noStore: true }), E = T.compose(S);
  const spb = S.spb, sd = spb / 16, nb = E.totalBars, ld = E.inst.filter((e) => e.ld === 1), bars = {};
  for (const e of ld) { const b = Math.floor(e.t / spb + 1e-6); (bars[b] = bars[b] || []).push(e); }
  const sig = {}; for (const b of Object.keys(bars)) { const L = bars[b].slice().sort((x, y) => x.t - y.t); sig[b] = { st: L.map((e) => Math.round((e.t - b * spb) / sd)), m: L.map((e) => e.m), sec: E.secs.findIndex((s) => b * spb >= s.t0 - 1e-6 && b * spb < s.t1 - 1e-6) }; }
  const jac = (A, B) => { const x = new Set(A), y = new Set(B); let k = 0; for (const v of x) if (y.has(v)) k++; return k / Math.max(1, x.size + y.size - k); };
  const sg = (m) => { const o = []; for (let i = 1; i < m.length; i++) o.push(Math.sign(m[i] - m[i - 1])); return o; };
  const sim = (p, q) => { const a1 = sg(p.m), b1 = sg(q.m), L = Math.min(a1.length, b1.length); let c = L ? 0 : 1; for (let i = 0; i < L; i++) if (a1[i] === b1[i]) c++; return .5 * jac(p.st, q.st) + .5 * (L ? c / L : 1); };
  const ks = Object.keys(sig).map(Number); let best = null, motifBars = 0; const match = {};
  for (const b of ks) { const mt = ks.filter((c) => c !== b && sim(sig[b], sig[c]) >= .75); match[b] = mt; if (mt.length >= 2) motifBars++; if (!best || mt.length > match[best].length) best = b; }
  const proto = best != null ? [best].concat(match[best]) : [], self = proto.length > 1 ? proto.slice(1).reduce((s, c) => s + sim(sig[best], sig[c]), 0) / (proto.length - 1) : 0;
  const hs = E.secs.filter((s) => s.name === 'hook'), hl = ld.filter((e) => hs.some((s) => e.t >= s.t0 - 1e-6 && e.t < s.t1)), ms = hl.map((e) => e.m).sort((x, y) => x - y);
  const range = ms.length ? ms[Math.floor(ms.length * .95)] - ms[Math.floor(ms.length * .05)] : 0, syn = hl.length ? hl.filter((e) => Math.round(((e.t % spb) / sd)) % 4 !== 0).length / hl.length : 0;
  const hb = ks.filter((b) => sig[b].sec >= 0 && E.secs[sig[b].sec].name === 'hook'), ib = ks.filter((b) => sig[b].sec >= 0 && E.secs[sig[b].sec].name === 'intro');
  const teaser = ib.some((b) => hb.some((c) => sim(sig[b], sig[c]) >= .6)); const bi = E.secs.findIndex((s) => s.name === 'break'); let ret = 0; if (bi >= 0) { const h2 = E.secs.slice(bi).find((s) => s.name === 'hook'); ret = h2 && proto.some((b) => b * spb >= h2.t0 - 1e-6 && b * spb < h2.t1) ? 1 : 0; }
  const pcs = [S.scale[0], S.scale[2], S.scale[4]]; let fin = 0, nf = 0; for (const s of hs) { const L = ld.filter((e) => e.t >= s.t0 - 1e-6 && e.t < s.t1).sort((x, y) => x.t - y.t); if (L.length) { const m = L[L.length - 1].m, pc = (((m - 60 - S.root) % 12) + 12) % 12; nf++; if (pcs.includes(pc)) fin++; } }
  let call = 0, nh = 0; for (const s of hs) { const b0 = Math.round(s.t0 / spb), b1 = Math.round(s.t1 / spb); for (let b = b0; b < b1; b++) { nh++; const l = (bars[b] || []).filter((e) => Math.round((e.t - b * spb) / sd) >= 10).length, bs = E.bass.filter((e) => e.t >= b * spb + 10 * sd - 1e-6 && e.t < (b + 1) * spb).length; const l12 = (bars[b] || []).filter((e) => Math.round((e.t - b * spb) / sd) >= 12).length; if (l12 === 0 && bs >= 2 && bs <= 6) call++; } }
  let hb0 = null, hm = []; for (const b of hb) { const mt = ks.filter((c) => c !== b && sim(sig[b], sig[c]) >= .75); if (!hb0 || mt.length > hm.length) { hb0 = b; hm = mt; } }
  const xs = new Set(); if (hb0 != null) { xs.add(E.secs[sig[hb0].sec].name); for (const c of hm) xs.add(E.secs[sig[c].sec].name); } const xsec = xs.size, xinst = hb0 != null ? new Set([sig[hb0].sec].concat(hm.map((c) => sig[c].sec))).size : 0;
  const win = []; for (const s of hs) { const b0 = Math.round(s.t0 / spb), b1 = Math.round(s.t1 / spb); for (let w = b0; w + 4 <= b1; w += 4) { const mm = ld.filter((e) => e.t >= w * spb - 1e-6 && e.t < (w + 4) * spb - 1e-6).map((e) => e.m); if (mm.length) win.push(Math.max(...mm) - Math.min(...mm)); } } win.sort((x, y) => x - y); const rangeP = win.length ? win[win.length >> 1] : 0;
  out.push({ pr, seed, nb, motif: motifBars / nb, reps: proto.length, self, range, rangeP, xsec, xinst, sync: syn, teaser: teaser ? 1 : 0, ret, fin: nf ? fin / nf : 0, call: nh ? call / nh : 0, nLead: ks.length }); }
 return out; }"""
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox']); ctx = b.new_context(); ctx.add_init_script(f"window.TS_LIB_BASE='{LIB}'"); pg = ctx.new_page()
    pg.on('pageerror', lambda e: print('PAGEERR', e)); pg.goto(URL); pg.wait_for_function('!!window.TSL', timeout=60000); res = pg.evaluate(JS, [PROMPTS, N]); b.close()
import statistics as st
keys = ['motif', 'reps', 'self', 'xsec', 'xinst', 'range', 'rangeP', 'sync', 'teaser', 'ret', 'fin', 'call']
print(f'n={len(res)} root={ROOT}')
for k in keys: print(f'  {k:7s} mean {st.mean(r[k] for r in res):.3f}  median {st.median(r[k] for r in res):.3f}  min {min(r[k] for r in res):.2f}  max {max(r[k] for r in res):.2f}')
print('  reps>=3: %d/%d' % (sum(1 for r in res if r['reps'] >= 3), len(res)))
if OUT: json.dump(res, open(OUT, 'w'), ensure_ascii=False)
