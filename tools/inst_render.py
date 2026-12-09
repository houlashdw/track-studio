#!/usr/bin/env python3
"""Сравнение инструментальных подсказок: рендер 8 подсказок в headless Chrome (app_root/index.html) -> 20 с самого громкого окна в mp3 + метрики сэмпл/синтез.
Запуск: python3 tools/inst_render.py <app_root> <out_dir> [--liboff] [--seed N]   (app_root — папка с index.html и lib/, например app; для «было» — распаковка git archive HEAD~)"""
import sys, os, json, base64, threading, http.server, functools, subprocess
import numpy as np, soundfile as sf
from playwright.sync_api import sync_playwright
ROOT, OUT = os.path.abspath(sys.argv[1]), sys.argv[2]; os.makedirs(OUT, exist_ok=True)
OFF = '--liboff' in sys.argv; SEED = int(sys.argv[sys.argv.index('--seed') + 1]) if '--seed' in sys.argv else 7
PR = ['electric guitar', 'distorted guitar', 'acoustic guitar', 'bass guitar phonk', 'digital keyboard', 'rhodes lofi', 'wurlitzer', 'classical guitar']
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a, **k): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=ROOT)); threading.Thread(target=srv.serve_forever, daemon=True).start()
url = f'http://127.0.0.1:{srv.server_port}/index.html'; LIBURL = f'http://127.0.0.1:{srv.server_port}/lib/'
JS = """async([pr,seed])=>{const t0=performance.now();const r=await TSL.generate(pr,{seed,noStore:true});const ms=performance.now()-t0;const b=TSL.wavBlob(r.L,r.R),u=new Uint8Array(await b.arrayBuffer());let s='';for(let i=0;i<u.length;i+=32768)s+=String.fromCharCode.apply(null,u.subarray(i,i+32768));
 return{b64:btoa(s),ms,src:(r.info.instReq||{}).src||null,got:(r.info.instReq||{}).got||null,lib:r.info.lib||null,line:r.info.line}}"""
res = {}
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox'])
    ctx = b.new_context(); ctx.add_init_script(f"window.TS_LIB_BASE='{LIBURL}';" + ("window.TS_LIB_OFF=1;" if OFF else "")); pg = ctx.new_page(); pg.on('pageerror', lambda e: print('PAGE ERROR', str(e)[:200])); pg.goto(url); pg.wait_for_function('!!window.TSL', timeout=30000)
    for pr in PR:
        r = pg.evaluate(JS, [pr, SEED]); name = pr.replace(' ', '_'); wav = f'{OUT}/{name}.wav'; open(wav, 'wb').write(base64.b64decode(r['b64']))
        x, sr = sf.read(wav); m = x.mean(1); w = int(20 * sr); hop = sr; best = max(range(0, max(1, len(m) - w), hop), key=lambda i: np.sqrt((m[i:i + w] ** 2).mean()))
        sf.write(f'{OUT}/{name}_20s.wav', x[best:best + w], sr); subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', f'{OUT}/{name}_20s.wav', '-b:a', '192k', f'{OUT}/{name}.mp3'], check=True); os.remove(f'{OUT}/{name}_20s.wav'); os.remove(wav)
        res[pr] = {'ms': round(r['ms']), 'src': r['src'], 'got': r['got'], 'lib': r['lib'] and {k: r['lib'][k] for k in ('n', 'mb', 'inst', 'bad')}}
        print(pr, '|', res[pr]['ms'], 'ms |', res[pr]['src'], '|', res[pr]['lib'])
    b.close()
json.dump(res, open(f'{OUT}/info.json', 'w'), ensure_ascii=False, indent=1)
