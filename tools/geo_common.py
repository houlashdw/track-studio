"""Общее для tools/test_geo.py: страница с nightcut+livephoto+photoworld, ORT/модель с диска, генерация синтетических «фото» нашим движком."""
import os, io, json, base64, threading, http.server, functools, tempfile
import numpy as np
from PIL import Image
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); NCDIR = os.path.join(REPO, 'app', 'lib', 'nc')
ORT_DIR = os.environ.get('ORT_DIR', '/home/claude/livephoto/ort/package/dist'); MODEL = os.path.join(REPO, 'app', 'lib', 'depth', 'dav2s_u8.onnx')
EV = "const ev={dur:60,bpm:120,seed:7,kick:[],snare:[],hat:[],b808:[],fx:[],lead:[],sections:[{name:'verse',t0:0,t1:20},{name:'hook',t0:20,t1:60}],palette:{profile:'experimental'}};for(let i=0;i<120;i++){ev.kick.push([i*.5,1]);if(i%2)ev.snare.push([i*.5,.9]);ev.hat.push([i*.25,.5]);if(i%4===0)ev.b808.push([i*.5,.6,40,.9]);}"
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a, **k): pass
def serve(tmpbase=None):
    tmp = tempfile.mkdtemp(prefix='geo_', dir=tmpbase or '/home/claude/geo')
    os.symlink(NCDIR, os.path.join(tmp, 'nc'))
    open(os.path.join(tmp, 'new.html'), 'w').write('<!doctype html><meta charset=utf-8><body><script src="nc/nightcut.js"></script><script src="nc/livephoto.js"></script><script src="nc/photoworld.js"></script>')
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=tmp)); threading.Thread(target=srv.serve_forever, daemon=True).start()
    return tmp, srv, f'http://127.0.0.1:{srv.server_port}/'
def route_for(pg):
    def route(r):
        u = r.request.url
        if u.startswith(('http://127.0.0.1', 'data:', 'blob:')): r.continue_(); return
        if 'cdn.jsdelivr.net/npm/onnxruntime-web@' in u: f = os.path.join(ORT_DIR, u.split('/dist/')[1]); pg.hits.append(os.path.basename(f)); r.fulfill(path=f, headers={'access-control-allow-origin': '*'})
        elif 'raw.githubusercontent.com/houlashdw/track-studio/main/app/lib/depth/dav2s_u8.onnx' in u: pg.hits.append('model'); r.fulfill(path=MODEL, headers={'access-control-allow-origin': '*'})
        else: pg.ext.append(u); r.abort()
    return route
def newpage(b, base):
    ctx = b.new_context(viewport={'width': 800, 'height': 600}); pg = ctx.new_page(); pg.errs = []; pg.ext = []; pg.hits = []
    pg.on('pageerror', lambda e: pg.errs.append(str(e)[:300])); pg.on('console', lambda m: (pg.errs.append(m.text[:300]) if m.type == 'error' and 'favicon' not in m.text and '404' not in m.text else None))
    ctx.route('**/*', route_for(pg)); pg.goto(base + 'new.html'); pg.wait_for_function('!!window.NightCutTS&&!!window.NightCutTS.live', timeout=30000)
    return ctx, pg
def dec(d): return np.asarray(Image.open(io.BytesIO(base64.b64decode(d.split(',')[1]))).convert('RGB'))
