#!/usr/bin/env python3
"""Уникальность треков локального движка (v8): N треков = подсказки × сиды, только планировщик+партитура (без аудио).
Наблюдаемые признаки (одни и те же для v7 и v8): темп, тоника, лад, прогрессия, паттерн кика, ритм-ДНК, тройка сэмплов (кик/снейр/хэт), корни лид/вторая/арп/пэд, fx.
Метрики: дубликаты, мин./медиана попарного расстояния, доли треков с общим лидом/прогрессией/паттерном/тройкой.
Запуск: python3 tools/uniq_stats.py [--root app_dir] [--n 500] [--json out.json] [--hist]  (--hist: v8 копит историю ts_hist между треками, как в приложении)"""
import sys, os, json, threading, http.server, functools, itertools, statistics
import numpy as np
from playwright.sync_api import sync_playwright
a = sys.argv[1:]; arg = lambda k, d=None: a[a.index(k) + 1] if k in a else d
ROOT = arg('--root') or os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'); N = int(arg('--n', 500)); OUT = arg('--json'); HIST = '--hist' in a
PROMPTS = ['', 'dark trap', 'soft lofi piano', 'glitch bitcrush', 'distort rage', 'bright hyperpop', 'drill', 'jump fast', 'breakbeat', 'ambient slow', 'phonk', 'plugg', 'experimental weird', 'cinematic piano', 'dark soft', 'fast distort bright', 'lofi cassette', 'hard 808', 'major bell', 'minor dark glitch']
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a, **k): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=ROOT)); threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f'http://127.0.0.1:{srv.server_port}/index.html'; LIB = f'http://127.0.0.1:{srv.server_port}/lib/'
JS = """async ([prompts, n, hist]) => {
  await TSL.libInit(); await TSL.smpInit(); const out = [], H = []; const T = TSL;
  for (let i = 0; i < n; i++) {
    const pr = prompts[i % prompts.length], seed = 1000 + Math.floor(i / prompts.length) * 37 + (i % prompts.length), P = T.parsePrompt(pr);
    const S = T.plan(P, seed, { pool: [], hist: hist ? H : [], noStore: true }); const E = T.compose(S); T.assign(E, S);
    if (hist && S.fp) T.histPush(H, S.fp);
    const hk = E.secs.find((s) => s.name === 'hook'), spb = S.spb, k = [], pick = (id) => { const e = E.drums.find((x) => x.id === id && x.t >= hk.t0 && x.f); return e ? e.f : ''; };
    for (const e of E.drums) if (e.id === 'kick' && e.t >= hk.t0 && e.t < hk.t0 + spb) k.push(Math.round((e.t - hk.t0) / (spb / 16)));
    const root = (n) => String(n || '').split('~')[0];
    out.push({ pr, seed, bpm: S.bpm, rt: S.root, sc: S.scale.join(','), pg: S.progA.join('') + '|' + S.progB.join(''), kick: k.join(','), tri: pick('kick') + '|' + pick('snare') + '|' + pick('hat'),
      lead: root(S.lead), lfull: S.lead, lset: T.leaves(S.lead).map((x) => x.n).sort().join('+'), cnt: root(S.counter), arp: root(S.arp), pad: root(S.pad), fx: S.fx.name, dens: S.dens, mk: S.mkind, g: S.genre, vec: S.vec || null, md: S.genome ? S.genome.md : null, tr: S.genome ? S.genome.tr : null,
      fp: S.fp || null });
  }
  if (T.fpDist) { const fps = out.map((o) => o.fp).filter(Boolean), d = []; for (let i = 0; i < fps.length; i++) for (let j = i + 1; j < fps.length; j++) d.push(T.fpDist(fps[i], fps[j])); d.sort((a, b) => a - b); out.gd = d.length ? { min: d[0], p1: d[Math.floor(d.length * .01)], med: d[Math.floor(d.length / 2)] } : null; }
  return { rows: out, gd: out.gd }; }"""
def dist(x, y):   # расстояние по наблюдаемым признакам (0..1), одинаковое для v7/v8
    d = 0; w = 0
    def add(wt, v): nonlocal d, w; d += wt * v; w += wt
    add(1, min(1, abs(x['bpm'] - y['bpm']) / 60)); add(.6, 0 if x['rt'] == y['rt'] else 1)
    sx = set(map(int, x['sc'].split(','))); sy = set(map(int, y['sc'].split(','))); add(1.2, len(sx ^ sy) / 7)
    px, py = x['pg'].split('|'), y['pg'].split('|'); add(1.2, 1 - sum(1 for p, q in zip(px[0] + px[1], py[0] + py[1]) if p == q) / max(1, len(px[0] + px[1])))
    kx, ky = set(x['kick'].split(',')), set(y['kick'].split(',')); add(1.2, 1 - len(kx & ky) / max(1, len(kx | ky)))
    tx, ty = x['tri'].split('|'), y['tri'].split('|'); add(1.2, 1 - sum(1 for p, q in zip(tx, ty) if p == q) / 3)
    add(2.0, statistics.mean([0 if x[k] == y[k] else 1 for k in ('lead', 'cnt', 'arp', 'pad')])); add(.4, 0 if x['fx'] == y['fx'] else 1); add(.5, abs(x['dens'] - y['dens']))
    return d / w
def main():
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox']); ctx = b.new_context(); ctx.add_init_script(f"window.TS_LIB_BASE='{LIB}'"); pg = ctx.new_page(); pg.goto(URL); pg.wait_for_function('!!(window.TSL && TSL.plan)', timeout=60000)
        pg.on('pageerror', lambda e: print('PAGEERR', e)); rr = pg.evaluate(JS, [PROMPTS, N, HIST]); res = rr['rows']; GD = rr['gd']; b.close()
    return res, GD
res, GD = main(); n = len(res)
keys = [json.dumps({k: r[k] for k in ('bpm', 'rt', 'sc', 'pg', 'kick', 'tri', 'lead', 'cnt', 'arp', 'pad', 'fx')}, sort_keys=True) for r in res]; dup = n - len(set(keys))
D = np.array([dist(res[i], res[j]) for i, j in itertools.combinations(range(n), 2)])
def share(f):   # доля треков, у которых значение встречается ещё у ≥1 трека
    from collections import Counter
    c = Counter(f(r) for r in res); return 100 * sum(v for v in c.values() if v > 1) / n, len(c)
def pairs(f):   # доля пар с одинаковым значением
    from collections import Counter
    c = Counter(f(r) for r in res); return 100 * sum(v * (v - 1) / 2 for v in c.values()) / (n * (n - 1) / 2)
rep = dict(gd=GD, n=n, dup=dup, dmin=float(D.min()), dp1=float(np.percentile(D, 1)), dmed=float(np.median(D)), dmean=float(D.mean()))
for nm, f in [('лид (семейство)', lambda r: r['lead']), ('лид (имя пресета)', lambda r: r['lfull']), ('лид (набор голосов-слоёв)', lambda r: r['lset']), ('прогрессия', lambda r: r['pg'].split('|')[0]), ('паттерн кика', lambda r: r['kick']), ('тройка сэмплов', lambda r: r['tri']), ('лад', lambda r: r['sc']), ('лид+вторая+арп+пэд', lambda r: r['lead'] + r['cnt'] + r['arp'] + r['pad'])]:
    s, u = share(f); rep[nm] = dict(share=round(s, 1), uniq=u, pairs=round(pairs(f), 2))
print(json.dumps(rep, ensure_ascii=False, indent=1))
if OUT: json.dump(dict(rep=rep, res=res), open(OUT, 'w'), ensure_ascii=False)
