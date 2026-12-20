#!/usr/bin/env python3
"""Эстетическая согласованность (v59): доля треков с «игрушечными» элементами (дудка/свисток, маллеты, пиццикато/арфа, чип, ковбелл) по ролям.
Только план+партитура + рендер нот каждого пресета в headless Chrome (дескриптор: гармоники, чистота тона, вибрато, спад, центроид, нечётные/чётные).
Запуск: python3 tools/coh_stats.py [--root app] [--n 200] [--prompts "dark trap|trap|drill|phonk|rage|тёмный трэп|грустный бит|"] [--nohist] [--json f] [--dump K]
"""
import sys, os, json, threading, http.server, functools, random
from playwright.sync_api import sync_playwright
a = sys.argv[1:]; arg = lambda k, d=None: a[a.index(k) + 1] if k in a else d
ROOT = arg('--root') or os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'); N = int(arg('--n', 200)); OUT = arg('--json'); HIST = '--nohist' not in a; DUMP = int(arg('--dump', 0))
PROMPTS = (arg('--prompts') or 'dark trap|trap|drill|phonk|rage|тёмный трэп|грустный бит|').split('|')
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a, **k): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=ROOT)); threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f'http://127.0.0.1:{srv.server_port}/index.html'; LIB = f'http://127.0.0.1:{srv.server_port}/lib/'
JS = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'coh_probe.js')).read()
def main():
    rnd = random.Random(11); allr = {}
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox']); ctx = b.new_context(); ctx.add_init_script(f"window.TS_LIB_BASE='{LIB}'"); pg = ctx.new_page(); pg.on('pageerror', lambda e: print('PAGEERR', str(e)[:200])); pg.goto(URL); pg.wait_for_function('!!(window.TSL && TSL.plan)', timeout=60000)
        for pr in PROMPTS:
            seeds = rnd.sample(range(1, 99999), N); rows = []
            H = []   # история живёт на странице между батчами
            pg.evaluate('()=>{window.__H=[]}')
            for i in range(0, N, 20):
                rows += pg.evaluate(JS, [pr, seeds[i:i + 20], HIST]); print(pr or '(пусто)', len(rows), flush=True)
            allr[pr or '(пусто)'] = rows
        b.close()
    return allr
allr = main()
def toy_any(r): return bool(r['toyName'] or r['toyAud'])
rep = {}
for pr, rows in allr.items():
    n = len(rows); d = {'n': n, 'toy_name%': round(100 * sum(1 for r in rows if r['toyName']) / n, 1), 'toy_aud%': round(100 * sum(1 for r in rows if r['toyAud']) / n, 1), 'toy_any%': round(100 * sum(1 for r in rows if toy_any(r)) / n, 1), 'toy_drum%': round(100 * sum(1 for r in rows if r.get('toyDrum')) / n, 1)}
    d['by_kind'] = {}
    for r in rows:
        for k in set(r['kinds']): d['by_kind'][k] = d['by_kind'].get(k, 0) + 1
    d['by_kind'] = {k: round(100 * v / n, 1) for k, v in sorted(d['by_kind'].items())}
    fam = {}
    for r in rows:
        for role, t in r['fam'].items(): fam.setdefault(role, {}); fam[role][t] = fam[role].get(t, 0) + 1
    d['fam'] = fam; d['avg_ms'] = round(sum(r['ms'] for r in rows) / n)
    d['rep5'] = {}
    for role in ['L', 'A', 'P']:
        c = tot = 0
        for i in range(1, n):
            prev = [rows[j]['fam'].get(role) for j in range(max(0, i - 5), i)]; tot += 1; c += rows[i]['fam'].get(role) in prev
        d['rep5'][role] = round(100 * c / max(1, tot), 1)
    rep[pr] = d
print(json.dumps(rep, ensure_ascii=False, indent=1))
if DUMP:
    for pr, rows in allr.items():
        k = 0
        for r in rows:
            if toy_any(r) and k < DUMP: k += 1; print('TOY', pr, r['seed'], json.dumps(r['toys'], ensure_ascii=False))
if OUT: json.dump({'rep': rep, 'rows': allr}, open(OUT, 'w'), ensure_ascii=False)
