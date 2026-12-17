#!/usr/bin/env python3
"""Повторы между недавними треками локального движка (v44): имитация «Создать» много раз подряд с одной подсказкой и живой историей ts_hist.
Только план+партитура (без аудио). Признаки на трек: семейство/корень/набор слоёв лида, арп, пэд, стаб, набор файлов ударных (Жаккар), 808-пара, прогрессия, лад, темп, паттерн кика,
мотив хука, профиль, fx, число тактов. Для окон 5 и 20: доля треков, у которых признак совпал хотя бы с одним из предыдущих w треков (для наборов — средний макс. Жаккар).
Запуск: python3 tools/rep_stats.py [--root app] [--n 40] [--prompts "phonk|dark trap|грустный бит|"] [--json f] [--nohist] [--liboff] [--pairs K]
  --nohist: без истории (как «первый запуск»); --liboff: lib/dr/dr2 недоступны (404) — размер пула; --pairs K: вывести K самых похожих пар (сид+подсказка) для аудио-проверки."""
import sys, os, json, threading, http.server, functools, random
from playwright.sync_api import sync_playwright
a = sys.argv[1:]; arg = lambda k, d=None: a[a.index(k) + 1] if k in a else d
ROOT = arg('--root') or os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'); N = int(arg('--n', 40)); OUT = arg('--json'); HIST = '--nohist' not in a; LIBOFF = '--liboff' in a; NP = int(arg('--pairs', 0))
PROMPTS = (arg('--prompts') or 'phonk|dark trap|грустный бит|').split('|')
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a, **k): pass
    def do_GET(self):
        if LIBOFF and self.path.startswith('/lib/'): self.send_error(404); return
        super().do_GET()
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=ROOT)); threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f'http://127.0.0.1:{srv.server_port}/index.html'; LIB = f'http://127.0.0.1:{srv.server_port}/lib/'
JS = """async ([pr, seeds, hist]) => {
  const T = TSL; await T.libInit(); await T.smpInit(); const H = [], out = [], root = (n) => String(n || '').split('~')[0];
  for (const seed of seeds) {
    const P = T.parsePrompt(pr), S = T.plan(P, seed, { pool: [], hist: hist ? H : [] }); const E = T.compose(S); T.assign(E, S); if (hist && S.fp) T.histPush(H, S.fp);
    const tag = (n) => (n && T.PRE[n] ? T.PRE[n].tag : ''), lay = (n) => (n ? T.leaves(n).map((x) => x.n).sort() : []);
    const kit = new Set(); for (const e of E.drums) if (e.f) kit.add(e.id + ':' + e.f);
    const p8 = (S.pal && S.pal['808']) || [];
    const hk = E.secs.find((s) => s.name === 'hook'), k = []; if (hk) for (const e of E.drums) if (e.id === 'kick' && e.t >= hk.t0 && e.t < hk.t0 + S.spb) k.push(Math.round((e.t - hk.t0) / (S.spb / 16)));
    out.push({ seed, pr, bpm: S.bpm, sc: S.scale.join(','), rt: S.root, pg: S.progA.join(''), kick: k.join(','), prof: S.prof.id, fx: S.fx.name, bars: E.totalBars,
      lead: root(S.lead), ltag: tag(S.lead), llay: lay(S.lead), hl: root(S.leadH), cnt: root(S.counter), ctag: tag(S.counter), arp: root(S.arp), atag: tag(S.arp), pad: root(S.pad), ptag: tag(S.pad), stab: root(S.stab), stag: tag(S.stab),
      kit: Array.from(kit), k808: [p8[0] && p8[0].f, p8[1] && p8[1].f].join('|'), mot: E.hm ? E.hm.H.join('.') + '/' + E.hm.c.join('.') : '', nused: (S.used || []).length, spec: S.spec, dr: S.dr ? S.dr.n : 0, md: S.genome ? S.genome.md : null, tr: S.genome ? S.genome.tr : null, palN: { kick: (S.pal.kick || []).length, hat: (S.pal.hat || []).length } });
  }
  return out; }"""
SETF = {'llay', 'kit'}
EQF = ['lead', 'ltag', 'cnt', 'arp', 'atag', 'pad', 'ptag', 'stab', 'k808', 'pg', 'sc', 'kick', 'mot', 'prof', 'fx', 'bars', 'rt']
def jac(x, y):
    x, y = set(x), set(y); u = len(x | y); return len(x & y) / u if u else 0
def stats(rows, w):
    res = {}; n = len(rows)
    for f in EQF:
        c = tot = 0
        for i in range(1, n):
            prev = rows[max(0, i - w):i]
            if f == 'stab' and not rows[i][f]: continue
            tot += 1; c += any(r[f] == rows[i][f] for r in prev)
        res[f] = round(100 * c / max(1, tot), 1)
    for f in SETF:
        m = []; hi = 0
        for i in range(1, n):
            mj = max(jac(r[f], rows[i][f]) for r in rows[max(0, i - w):i]); m.append(mj); hi += mj >= (.6 if f == 'llay' else .5)
        res[f + '_maxJ'] = round(sum(m) / len(m), 2); res[f + '_>=.5'] = round(100 * hi / len(m), 1)
    c = 0
    for i in range(1, n):   # «ощущение повтора»: тембр лида (семейство) + арп + пэд те же, что у одного и того же недавнего трека
        c += any(r['ltag'] == rows[i]['ltag'] and r['atag'] == rows[i]['atag'] and r['ptag'] == rows[i]['ptag'] for r in rows[max(0, i - w):i])
    res['3tags_same_track'] = round(100 * c / (n - 1), 1)
    c = 0
    for i in range(1, n):   # одинаковые лид-тег И набор ударных (Жаккар ≥ .5) у одного недавнего
        c += any(r['ltag'] == rows[i]['ltag'] and jac(r['kit'], rows[i]['kit']) >= .5 for r in rows[max(0, i - w):i])
    res['lead+kit_same_track'] = round(100 * c / (n - 1), 1)
    return res
def main():
    rnd = random.Random(7); allr = {}
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox']); ctx = b.new_context(); ctx.add_init_script(f"window.TS_LIB_BASE='{LIB}'"); pg = ctx.new_page(); pg.on('pageerror', lambda e: print('PAGEERR', str(e)[:200])); pg.goto(URL); pg.wait_for_function('!!(window.TSL && TSL.plan)', timeout=60000)
        for pr in PROMPTS:
            seeds = rnd.sample(range(1, 99999), N); allr[pr or '(пусто)'] = pg.evaluate(JS, [pr, seeds, HIST])
        b.close()
    return allr
allr = main(); rep = {}; pool = {}
for pr, rows in allr.items():
    rep[pr] = {'w5': stats(rows, 5), 'w20': stats(rows, 20), 'distinct': {f: len(set(json.dumps(r[f]) for r in rows)) for f in EQF}, 'files_per_track': sum(r['nused'] for r in rows) / len(rows), 'dr_per_track': sum(r['dr'] for r in rows) / len(rows), 'palN': rows[0]['palN'], 'md_min': min(r['md'] for r in rows if r['md'] is not None), 'tr_mean': sum(r['tr'] or 0 for r in rows) / len(rows)}
for w in ('w5', 'w20'):
    print('== окно', w)
    ks = list(next(iter(rep.values()))[w].keys()); print('%-22s' % '', *['%12s' % (p or '(пусто)')[:12] for p in rep])
    for k in ks: print('%-22s' % k, *['%12s' % rep[p][w][k] for p in rep])
print('== distinct'); 
for k in EQF: print('%-22s' % k, *['%12s' % rep[p]['distinct'][k] for p in rep])
print('files/track', [round(rep[p]['files_per_track'], 1) for p in rep], 'dr/track', [round(rep[p]['dr_per_track'], 1) for p in rep], 'palN', [rep[p]['palN'] for p in rep], 'md_min', [round(rep[p]['md_min'], 2) for p in rep], 'tr_mean', [round(rep[p]['tr_mean'], 2) for p in rep])
if NP:   # самые похожие пары внутри окна 5 по сумме совпадений
    ps = []
    for pr, rows in allr.items():
        for i in range(1, len(rows)):
            for j in range(max(0, i - 5), i):
                x, y = rows[i], rows[j]; s = sum(x[f] == y[f] for f in ('ltag', 'atag', 'ptag', 'k808', 'pg', 'mot', 'prof', 'fx')) + 2 * jac(x['kit'], y['kit']) + jac(x['llay'], y['llay']); ps.append((s, pr, x['seed'], y['seed']))
    ps.sort(reverse=True); print('pairs', json.dumps(ps[:NP], ensure_ascii=False))
if OUT: json.dump(dict(rep=rep, rows=allr), open(OUT, 'w'), ensure_ascii=False)
