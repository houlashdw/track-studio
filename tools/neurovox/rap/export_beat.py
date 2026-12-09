#!/usr/bin/env python3
"""Инструментал + события движка (без голоса) для рэп-прототипа. APP=<папка app> python3 export_beat.py <out> "подсказка" сид имя"""
import sys, os, json, base64, threading, http.server, functools
import numpy as np, soundfile as sf
from playwright.sync_api import sync_playwright
ROOT = os.environ.get('APP') or os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'app'); out, pr, seed, name = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
os.makedirs(out, exist_ok=True)
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a, **k): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=ROOT)); threading.Thread(target=srv.serve_forever, daemon=True).start()
B64 = "(a)=>{const u=new Uint8Array(a.buffer,a.byteOffset,a.byteLength);let s='';for(let i=0;i<u.length;i+=32768)s+=String.fromCharCode.apply(null,u.subarray(i,i+32768));return btoa(s)}"
JS = """async([pr,seed])=>{const b64=%s;const r=await TSL.generate(pr,{seed,noStore:true,keepStems:false});return{sr:r.sr||44100,L:b64(r.L),R:b64(r.R),ev:TSL.lastEvents,info:TSL.lastInfo}}""" % B64
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox'])
    ctx = b.new_context(); ctx.add_init_script(f"window.TS_LIB_BASE='http://127.0.0.1:{srv.server_port}/lib/'"); pg = ctx.new_page()
    pg.goto(f'http://127.0.0.1:{srv.server_port}/index.html'); pg.wait_for_function('!!window.TSL', timeout=30000)
    r = pg.evaluate(JS, [pr + ' novox', seed]); b.close()
f = lambda s: np.frombuffer(base64.b64decode(s), dtype=np.float32)
sr = int(r['sr']); L, R = f(r['L']), f(r['R']); sf.write(f'{out}/{name}_music.wav', np.stack([L, R], 1), sr)
ev = r['ev']; ev['sr'] = sr; ev['prompt'] = pr; ev['seed'] = seed; ev['profile'] = (r.get('info') or {}).get('profile'); ev['dur'] = len(L) / sr
json.dump(ev, open(f'{out}/{name}.json', 'w'))
print(name, 'bpm', ev['bpm'], 'dur', round(len(L) / sr, 1), 'keys', list(ev.keys()), 'prof', ev['profile'])
print([(s['name'], round(s['t0'], 1), round(s['t1'], 1)) for s in ev['sections']])
