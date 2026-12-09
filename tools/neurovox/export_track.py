#!/usr/bin/env python3
"""Экспорт из движка (headless Chrome, как tools/test_vox.py): инструментал (стем mx, без голоса), ноты голоса, секции, темп.
python3 export_track.py <папка> "подсказка" сид имя"""
import sys, os, json, base64, threading, http.server, functools
import numpy as np, soundfile as sf
from playwright.sync_api import sync_playwright
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'app'); out, pr, seed, name = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
os.makedirs(out, exist_ok=True)
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a, **k): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=ROOT)); threading.Thread(target=srv.serve_forever, daemon=True).start()
B64 = "(a)=>{const u=new Uint8Array(a.buffer,a.byteOffset,a.byteLength);let s='';for(let i=0;i<u.length;i+=32768)s+=String.fromCharCode.apply(null,u.subarray(i,i+32768));return btoa(s)}"
JS = """async([pr,seed])=>{const b64=%s;const r=await TSL.generate(pr,{seed,noStore:true,keepStems:true});const st=TSL.stems||{};return{sr:r.sr||44100,mx:st.mx?b64(st.mx):null,L:b64(r.L),R:b64(r.R),ev:TSL.lastEvents}}""" % B64
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox'])
    ctx = b.new_context(); ctx.add_init_script(f"window.TS_LIB_BASE='http://127.0.0.1:{srv.server_port}/lib/'"); pg = ctx.new_page()
    pg.goto(f'http://127.0.0.1:{srv.server_port}/index.html'); pg.wait_for_function('!!window.TSL', timeout=30000)
    r = pg.evaluate(JS, [pr + ' vocaloid', seed]); b.close()
f = lambda s: np.frombuffer(base64.b64decode(s), dtype=np.float32)
sr = int(r['sr']); L, R = f(r['L']), f(r['R']); mx = f(r['mx']) if r['mx'] else None
print('sr', sr, 'len', len(L) / sr, 'mx', None if mx is None else (len(mx), mx.shape))
sf.write(f'{out}/{name}_full_vox_v12.wav', np.stack([L, R], 1), sr)
if mx is not None:
    if len(mx) == 2 * len(L): mx = mx.reshape(-1, 2)
    elif len(mx) == len(L): mx = np.stack([mx, mx], 1)
    else: mx = mx.reshape(2, -1).T if len(mx) % 2 == 0 else mx[:, None]
    sf.write(f'{out}/{name}_music.wav', mx, sr)
ev = r['ev']; json.dump({'sr': sr, 'bpm': ev['bpm'], 'sections': ev['sections'], 'vox': ev['vox'], 'lead': ev['lead']}, open(f'{out}/{name}.json', 'w'))
print('bpm', ev['bpm'], [ (s['name'], round(s['t0'],1), round(s['t1'],1)) for s in ev['sections']], 'vox n', len(ev['vox']))
