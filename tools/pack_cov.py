#!/usr/bin/env python3
"""Покрытие паков/жанров/тембров планировщиком локального режима: N сидов без подсказки (режим «свободно») + по одной подсказке на жанр.
python3 tools/pack_cov.py [N=600]"""
import sys, os, json, collections, threading, http.server, functools
from playwright.sync_api import sync_playwright
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'); N = int(sys.argv[1]) if len(sys.argv) > 1 else 600
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a, **k): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=ROOT)); threading.Thread(target=srv.serve_forever, daemon=True).start()
ix = json.load(open(os.path.join(ROOT, 'smp', 'index.json'))); allp = sorted({it['src'] for c, v in ix.items() if c != '_credits' for it in v})
JS = """([pr,n])=>{const o=[];for(let s=1;s<=n;s++){const S=TSL.plan(TSL.parsePrompt(pr),s*7+3);o.push({g:S.genre,p:S.packs,b8:S.b8,brk:!!S.brk,inst:[S.lead,S.leadH,S.counter,S.arp,S.pad,S.leadB]})}return o}"""
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox']); pg = b.new_page(); pg.goto(f'http://127.0.0.1:{srv.server_port}/index.html'); pg.wait_for_function('window.TSL')
    for pr in ['', 'trap', 'drill', 'phonk', 'plugg', 'rage', 'lofi', 'jumpstyle', 'hardstyle', 'breakbeat', 'dnb']:
        r = pg.evaluate(JS, [pr, N if pr == '' else 150]); pc = collections.Counter(x for o in r for x in o['p']); gc = collections.Counter(o['g'] for o in r); ic = collections.Counter(x for o in r for x in o['inst'])
        if pr == '':
            cov = [q for q in allp if pc[q]]; print(f'СВОБОДНО ({N} сидов): паков достижимо {len(cov)}/{len(allp)} = {100*len(cov)/len(allp):.0f}%; мёртвые: {[q for q in allp if not pc[q]]}')
            print('  жанры:', dict(gc)); print('  паки (доля сидов, где выбран):', {q: round(pc[q] / len(r), 2) for q in allp}); print('  brk-нарезка в', sum(o['brk'] for o in r), 'из', len(r), '; тембры:', len(ic), 'шт.')
        else: print(f'{pr:10s} жанр {dict(gc)} паков {len(pc)}  тембров {len(ic)}  brk {sum(o["brk"] for o in r)}')
    b.close()
