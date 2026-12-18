#!/usr/bin/env python3
"""Обложка из кадра клипа (v47, TS-NC + cover.js drawFrame): headless Chrome + настоящий index.html.
5 треков разных профилей -> обложки 1080x1080 (+1 в 1080x1920): разные, не пустые/тёмные, статичное зерно (2 рендера равны), «Другая обложка» меняет кадр,
откат без nightcut.js, своя картинка приоритетнее, нет внешних запросов кроме raw.githubusercontent и 127.0.0.1. Образцы и контактный лист: /dev/shm/cover_frame/
Запуск: python3 tools/test_cover_frame.py [samples=/dev/shm/cover_frame]"""
import sys, os, io, base64, threading, http.server, functools, shutil
from playwright.sync_api import sync_playwright
from PIL import Image, ImageDraw
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app')
SAMP = sys.argv[1] if len(sys.argv) > 1 else '/dev/shm/cover_frame'
os.makedirs(SAMP, exist_ok=True)
RUNS = [('dark phonk', 101), ('soft piano lofi', 103), ('bright fast hyperpop', 104), ('ambient', 113), ('drill', 106)]
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a, **k): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=ROOT)); threading.Thread(target=srv.serve_forever, daemon=True).start()
PORT = srv.server_port; url = f'http://127.0.0.1:{PORT}/index.html'; LIBURL = f'http://127.0.0.1:{PORT}/lib/'
res = []
def check(n, ok, info=''):
    res.append(bool(ok)); print(('OK   ' if ok else 'FAIL ') + n + ('  ' + str(info) if info != '' else ''), flush=True)
def img(u): return Image.open(io.BytesIO(base64.b64decode(u.split(',')[1]))).convert('RGB')
def stats(im):
    s = im.resize((64, 64)); px = list(s.convert('L').getdata()); m = sum(px) / len(px)
    h = [0] * 16
    for v in px: h[v // 16] += 1
    import math
    ent = -sum(c / len(px) * math.log2(c / len(px)) for c in h if c)
    return m, ent
def dist(a, b):
    x = list(a.resize((32, 32)).getdata()); y = list(b.resize((32, 32)).getdata()); return sum(sum(abs(p - q) for p, q in zip(u, v)) for u, v in zip(x, y)) / (len(x) * 3)
JS = """async([p,s,v,tall])=>{await TSL.generate(p,{seed:s,noStore:true});const ev=TSL.lastEvents;CLOUD.seed=ev.seed;CLOUD.local=true;
 const c=document.createElement('canvas');const t0=performance.now();const r=await TSNC.cover(c,v,'',{tall});const ms=performance.now()-t0;
 return {r:r&&{style:r.style,frame:!!r.frame,frameT:r.frameT,world:r.world,lum:r.lum,ms:r.ms,w:r.w,h:r.h},tot:Math.round(ms),url:c.toDataURL('image/png')}}"""
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox', '--use-gl=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'])
    def newpage(block=False):
        ctx = b.new_context(viewport={'width': 1000, 'height': 900}); ctx.add_init_script(f"window.TS_LIB_BASE='{LIBURL}'")
        if block: ctx.route('**/nc/nightcut.js', lambda r: r.abort())
        pg = ctx.new_page(); pg.errs = []; pg.reqs = []
        pg.on('pageerror', lambda e: pg.errs.append(str(e)[:200]))
        pg.on('request', lambda r: pg.reqs.append(r.url))
        pg.goto(url); pg.wait_for_function('!!window.TSL && !!window.TSNC', timeout=40000); pg.wait_for_timeout(800); return pg
    pg = newpage(); covers = []; info = []
    pg.evaluate("TSNC.load('cover.js')")
    for prompt, seed in RUNS:
        o = pg.evaluate(JS, [prompt, seed, 0, False]); im = img(o['url']); im.save(f'{SAMP}/cover_{seed}.png'); covers.append(im); info.append(o)
        m, e = stats(im)
        check(f'[{prompt}] кадр клипа, 1080x1080, не пустой/не чёрный', o['r'] and o['r']['frame'] and im.size == (1080, 1080) and 22 < m < 215 and e > 2.2, (o['r']['style'], o['r']['world'], round(m), round(e, 2), o['tot'], 'ms'))
    d = [dist(covers[i], covers[j]) for i in range(5) for j in range(i + 1, 5)]
    check('5 обложек разные (мин. расстояние > 8)', min(d) > 8, round(min(d), 1))
    check('стилей >= 3 разных', len({i['r']['style'] for i in info}) >= 3, [i['r']['style'] for i in info])
    # статичность: тот же сид/вариант -> побитово
    a = pg.evaluate(JS, ['dark phonk', 101, 0, False]); check('два рендера одного сида равны (зерно статичное)', a['url'] == info[0]['url'])
    # время (кадр уже в кэше -> только стилизация)
    check('стилизация из кэша кадра <= 1500 мс', a['r']['ms'] <= 1500, a['r']['ms'])
    v1 = pg.evaluate(JS, ['dark phonk', 101, 1, False]); v2 = pg.evaluate(JS, ['dark phonk', 101, 2, False])
    for k, v in ((1, v1), (2, v2)): img(v['url']).save(f'{SAMP}/cover_101_v{k}.png')
    check('«Другая обложка» меняет кадр/стиль', dist(img(a['url']), img(v1['url'])) > 8 and dist(img(v1['url']), img(v2['url'])) > 8 and v1['r']['frameT'] != a['r']['frameT'], (a['r']['frameT'], v1['r']['frameT'], v2['r']['frameT'], v1['r']['style']))
    t = pg.evaluate(JS, ['dark phonk', 101, 0, True]); it = img(t['url']); it.save(f'{SAMP}/cover_101_1080x1920.png')
    check('9:16 = 1080x1920, из того же кадра', it.size == (1080, 1920) and t['r']['frameT'] == a['r']['frameT'])
    first = pg.evaluate("async()=>{const c=document.createElement('canvas');const t0=performance.now();await TSNC.cover(c,7,'');return Math.round(performance.now()-t0)}")
    print('   новый кадр (рендер 5 кандидатов + стиль), мс:', first)
    # своя картинка приоритетнее
    sy = Image.new('RGB', (800, 800), (200, 40, 40)); bio = io.BytesIO(); sy.save(bio, 'PNG')
    cust = pg.evaluate("""async(b64)=>{const bin=atob(b64),u=new Uint8Array(bin.length);for(let i=0;i<bin.length;i++)u[i]=bin.charCodeAt(i);await TSNC.setImage(new File([u],'a.png',{type:'image/png'}));
      const c=document.createElement('canvas');const r=await TSNC.cover(c,0,'');await TSNC.resetImage();return {custom:!!(r&&r.custom),frame:!!(r&&r.frame)}}""", base64.b64encode(bio.getvalue()).decode())
    check('своя картинка приоритетнее кадра', cust['custom'] and not cust['frame'], cust)
    foreign = [u for u in pg.reqs if not u.startswith(f'http://127.0.0.1:{PORT}') and not u.startswith(('data:', 'blob:', 'https://raw.githubusercontent.com', 'https://fonts.'))]
    check('нет внешних запросов кроме raw.githubusercontent/127.0.0.1', not foreign, foreign[:3])
    check('ошибок страницы нет', not pg.errs, pg.errs[:2])
    # откат без nightcut
    pg2 = newpage(block=True); pg2.evaluate("TSNC.load('cover.js')")
    f = pg2.evaluate(JS, ['dark phonk', 101, 0, False]); check('без модуля nightcut — старая рисованная обложка', f['r'] and not f['r']['frame'] and f['r']['style'] in ('ink', 'gouache', 'linocut', 'pixel', 'manga'), f['r'] and f['r']['style'])
    # контактный лист
    ims = covers + [img(v1['url']), img(v2['url'])]
    sheet = Image.new('RGB', (3 * 360, 3 * 360), (20, 20, 20))
    for i, im in enumerate(ims[:6]): sheet.paste(im.resize((360, 360)), ((i % 3) * 360, (i // 3) * 360))
    sheet.paste(it.resize((202, 360)), (0, 720)); sheet.save(f'{SAMP}/sheet.png')
    b.close()
print(f'\n{sum(res)}/{len(res)} OK; образцы: {SAMP}')
sys.exit(0 if all(res) else 1)
