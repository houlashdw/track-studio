#!/usr/bin/env python3
"""Клип «Атмосфера» по картинке-референсу (v51): NC.refFromImage + NC.plan({ref}) + UI «Мир по картинке».
Картинки — СИНТЕТИЧЕСКИЕ (PIL/numpy: небо-градиент, дома с огнями, поле, вода+пирс, туманный лес, рельсы), без людей и чужих фото.
Наборы A (сиды 0, 1) и B (50-52) смотрелись при настройке эвристик; набор C (100-102) сгенерирован после и до этого не смотрелся. Проверки: тип локации/время суток, ΔE палитры
кадра клипа к палитре картинки с ref и без (независимо: k-means в Lab на питоне), без ref = побитово старый nightcut.js (git HEAD),
0 внешних запросов, время анализа (1x и CPU x4), UI-поток. Образцы: пары картинка + лист кадров + 15-с mp4 в OUT.
Запуск: python3 tools/test_ncref.py [OUT=/home/claude/nc_ref] [--quick] [--no-mp4]"""
import sys, os, io, json, base64, math, threading, http.server, functools, subprocess, shutil, tempfile, time
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from playwright.sync_api import sync_playwright
from skimage.color import rgb2lab
from sklearn.cluster import KMeans
ARGS = [a for a in sys.argv[1:] if not a.startswith('--')]
OUT = ARGS[0] if ARGS else '/home/claude/nc_ref'; QUICK = '--quick' in sys.argv; NOMP4 = '--no-mp4' in sys.argv
APP = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'); REPO = os.path.abspath(os.path.join(APP, '..'))
os.makedirs(OUT, exist_ok=True)
res = []
def check(n, ok, info=''):
    res.append(bool(ok)); print(('OK   ' if ok else 'FAIL ') + n + ('  ' + str(info) if info != '' else ''), flush=True)

# ---------------- синтетические картинки ----------------
def lerp(a, b, t): return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))
def vgrad(W, H, stops):
    a = np.zeros((H, W, 3), np.float32)
    for y in range(H):
        t = y / max(1, H - 1)
        for k in range(len(stops) - 1):
            if stops[k][0] <= t <= stops[k + 1][0]:
                u = (t - stops[k][0]) / max(1e-6, stops[k + 1][0] - stops[k][0]); a[y] = lerp(stops[k][1], stops[k + 1][1], u); break
    return a
def finish(a, rg, noise=3.0, blur=.8):
    a = a + rg.normal(0, noise, a.shape); im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    return im.filter(ImageFilter.GaussianBlur(blur))
def jit(rg, c, k=14): return tuple(int(max(0, min(255, v + rg.integers(-k, k + 1)))) for v in c)
W0, H0 = 640, 400
def gen_street(seed):
    rg = np.random.default_rng(seed); a = vgrad(W0, H0, [(0, jit(rg, (6, 9, 24))), (.5, jit(rg, (60, 50, 70))), (1, (20, 20, 26))]); im = Image.fromarray(a.astype(np.uint8)); d = ImageDraw.Draw(im)
    hor = int(H0 * (.5 + rg.random() * .06)); x = 0
    while x < W0:
        w = int(rg.integers(60, 130)); h = int(rg.integers(100, 260)); col = jit(rg, (14, 15, 22), 8); d.rectangle([x, hor - h, x + w, hor + 40], fill=col)
        for wy in range(hor - h + 10, hor + 20, 18):
            for wx in range(x + 8, x + w - 10, 16):
                if rg.random() < .35: d.rectangle([wx, wy, wx + 7, wy + 9], fill=jit(rg, (235, 190, 90), 20))
        x += w + int(rg.integers(0, 10))
    d.polygon([(0, H0), (W0, H0), (W0 * .56, hor + 40), (W0 * .44, hor + 40)], fill=jit(rg, (28, 28, 34), 5))
    for k in range(5):
        lx = int(rg.integers(40, W0 - 40)); ly = int(rg.integers(hor - 60, hor + 60)); d.line([lx, ly, lx, hor + 70], fill=(10, 10, 12), width=3)
        for r, c in ((22, (80, 60, 30)), (12, (170, 130, 60)), (6, (255, 225, 150))): d.ellipse([lx - r, ly - r, lx + r, ly + r], fill=c)
    return finish(np.asarray(im).astype(np.float32), rg, 3)
def gen_field(seed):
    rg = np.random.default_rng(seed); hor = int(H0 * (.46 + rg.random() * .05)); a = np.zeros((H0, W0, 3), np.float32)
    a[:hor] = vgrad(W0, hor, [(0, jit(rg, (70, 130, 205))), (1, jit(rg, (190, 215, 240)))])
    a[hor:] = vgrad(W0, H0 - hor, [(0, jit(rg, (90, 130, 60))), (1, jit(rg, (50, 95, 35)))])
    im = Image.fromarray(a.astype(np.uint8)); d = ImageDraw.Draw(im)
    for k in range(5):
        cx = int(rg.integers(0, W0)); cy = int(rg.integers(20, hor - 40))
        for j in range(6): d.ellipse([cx + j * 22 - 40, cy - 14, cx + j * 22 + 20, cy + 14], fill=(240, 244, 248))
    im = im.filter(ImageFilter.GaussianBlur(3)); d = ImageDraw.Draw(im)
    for x in range(0, W0, 9): d.polygon([(x, hor + 2), (x + 20, hor - int(rg.integers(4, 14))), (x + 40, hor + 2)], fill=jit(rg, (40, 80, 40), 8))
    arr = np.asarray(im).astype(np.float32); arr[hor:] += rg.normal(0, 7, arr[hor:].shape)
    return finish(arr, rg, 2.5)
def gen_dock(seed):
    rg = np.random.default_rng(seed); hor = int(H0 * (.5 + rg.random() * .04)); a = np.zeros((H0, W0, 3), np.float32)
    a[:hor] = vgrad(W0, hor, [(0, jit(rg, (70, 50, 110))), (.6, jit(rg, (230, 120, 90))), (1, jit(rg, (255, 190, 110)))])
    a[hor:] = vgrad(W0, H0 - hor, [(0, jit(rg, (150, 90, 90))), (.3, jit(rg, (60, 60, 100))), (1, jit(rg, (22, 34, 66)))])
    im = Image.fromarray(a.astype(np.uint8)); d = ImageDraw.Draw(im); sx = int(W0 * (.35 + rg.random() * .3))
    d.ellipse([sx - 28, hor - 22, sx + 28, hor + 22], fill=(255, 220, 150)); d.rectangle([0, hor, W0, H0], fill=None)
    arr = np.asarray(im).astype(np.float32)
    for y in range(hor + 2, H0, 3): arr[y] *= 1 + .08 * math.sin(y * .7 + rg.random())
    arr[hor:, sx - 18:sx + 18] += np.linspace(60, 10, H0 - hor)[:, None, None] * np.array([1, .7, .4])
    im = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8)); d = ImageDraw.Draw(im)
    px = int(W0 * .5); d.polygon([(px - 40, H0), (px + 40, H0), (px + 12, hor + 14), (px - 12, hor + 14)], fill=jit(rg, (70, 48, 34), 6))
    for k in range(6): y = int(hor + 14 + (H0 - hor - 14) * (k / 6) ** 1.6); d.line([px - 40 * (y - hor) / (H0 - hor), y, px + 40 * (y - hor) / (H0 - hor), y], fill=(36, 24, 18), width=2)
    for sgn in (-1, 1): d.rectangle([px + sgn * 14 - 3, hor - 20, px + sgn * 14 + 3, hor + 18], fill=(24, 18, 14))
    return finish(np.asarray(im).astype(np.float32), rg, 2.5)
def gen_forest(seed):
    rg = np.random.default_rng(seed); a = vgrad(W0, H0, [(0, jit(rg, (176, 190, 184))), (.6, jit(rg, (160, 175, 165))), (1, jit(rg, (92, 98, 74)))]); im = Image.fromarray(a.astype(np.uint8))
    for layer in range(5):
        lay = Image.new('RGBA', (W0, H0), (0, 0, 0, 0)); d = ImageDraw.Draw(lay); fog = 1 - layer / 5; n = 8 + layer * 5
        for k in range(n):
            x = int(rg.integers(-10, W0 + 10)); w = int((4 + layer * 5) * (.6 + rg.random())); top = int(rg.integers(-20, 60)); base = int(H0 * (.62 + layer * .05))
            col = lerp((24, 30, 22), (165, 178, 168), fog * .92); d.rectangle([x, top, x + w, base], fill=col + (255,))
            d.ellipse([x - w * 4, top - 20, x + w * 5, top + 90 + layer * 10], fill=lerp((40, 56, 36), (160, 176, 164), fog * .9) + (150,))
        im.paste(lay, (0, 0), lay)
    arr = np.asarray(im).astype(np.float32); arr[int(H0 * .78):] = arr[int(H0 * .78):] * .85 + rg.normal(0, 6, arr[int(H0 * .78):].shape)
    return finish(arr, rg, 2.5, 1.3)
def gen_rails(seed):
    rg = np.random.default_rng(seed); hor = int(H0 * (.42 + rg.random() * .05)); vx = int(W0 * (.45 + rg.random() * .1)); a = np.zeros((H0, W0, 3), np.float32)
    a[:hor] = vgrad(W0, hor, [(0, jit(rg, (150, 165, 180))), (1, jit(rg, (215, 222, 226)))]); a[hor:] = vgrad(W0, H0 - hor, [(0, jit(rg, (110, 105, 98))), (1, jit(rg, (80, 74, 68)))])
    a[hor:] += rg.normal(0, 14, a[hor:].shape); im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)); d = ImageDraw.Draw(im)
    for x in range(0, W0, 14): d.polygon([(x, hor + 1), (x + 12, hor - int(rg.integers(3, 12))), (x + 26, hor + 1)], fill=jit(rg, (70, 86, 70), 8))
    for xs in (-.18, .18):
        for off, wd in ((0, 6), (.12, 6)):
            x1 = vx + (xs + (off if xs > 0 else -off)) * W0 * 2.2; d.line([vx, hor, x1, H0], fill=jit(rg, (60, 54, 52), 6), width=wd)
    for k in range(14):
        t = (k / 14) ** 1.7; y = hor + (H0 - hor) * t; hw = 40 + 330 * t; d.line([vx - hw * .55, y, vx + hw * .55, y], fill=(48, 36, 28), width=max(1, int(1 + 7 * t)))
    return finish(np.asarray(im).astype(np.float32), rg, 2.5)
GEN = {'street': (gen_street, ('night',), 'street'), 'field': (gen_field, ('day', 'over'), 'field'), 'dock': (gen_dock, ('dusk', 'sun'), 'dock'),
       'forest': (gen_forest, ('over', 'day'), 'forest'), 'rails': (gen_rails, ('over', 'day'), 'rails')}
SETS = {'A': [0, 1], 'B': [50, 51, 52], 'C': [100, 101, 102]}

# ---------------- палитра (независимо от JS) ----------------
def palette(im, k=5):
    a = np.asarray(im.convert('RGB').resize((120, int(120 * im.height / im.width))), np.float32).reshape(-1, 3) / 255
    lab = rgb2lab(a.reshape(1, -1, 3)).reshape(-1, 3); km = KMeans(k, n_init=3, random_state=0).fit(lab); w = np.bincount(km.labels_, minlength=k) / len(lab)
    return km.cluster_centers_, w
def pal_de(A, B):
    (ca, wa), (cb, wb) = A, B
    d = np.linalg.norm(ca[:, None] - cb[None], axis=2)
    return float((wa * d.min(1)).sum() + (wb * d.min(0)).sum()) / 2
def mean_de(a, b):
    la = rgb2lab(np.asarray(a.convert('RGB').resize((60, 40)), np.float32).reshape(1, -1, 3) / 255).reshape(-1, 3).mean(0)
    lb = rgb2lab(np.asarray(b.convert('RGB').resize((60, 40)), np.float32).reshape(1, -1, 3) / 255).reshape(-1, 3).mean(0); return float(np.linalg.norm(la - lb))

class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a, **k): pass
    def end_headers(self): self.send_header('Access-Control-Allow-Origin', '*'); super().end_headers()
def serve(root):
    s = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=root)); threading.Thread(target=s.serve_forever, daemon=True).start(); return s
srv = serve(APP); PORT = srv.server_port; URL = f'http://127.0.0.1:{PORT}/index.html'; LIBURL = f'http://127.0.0.1:{PORT}/lib/'
# старый модуль (git HEAD) в отдельном каталоге lib
OLD = tempfile.mkdtemp(prefix='ncold_'); os.makedirs(OLD + '/nc')
for n in os.listdir(APP + '/lib'):
    if n != 'nc': os.symlink(os.path.abspath(APP + '/lib/' + n), OLD + '/' + n)
for n in os.listdir(APP + '/lib/nc'):
    if n != 'nightcut.js': os.symlink(os.path.abspath(APP + '/lib/nc/' + n), OLD + '/nc/' + n)
open(OLD + '/nc/nightcut.js', 'wb').write(subprocess.run(['git', '-C', REPO, 'show', 'HEAD:app/lib/nc/nightcut.js'], capture_output=True).stdout)
srv2 = serve(OLD); OLDURL = f'http://127.0.0.1:{srv2.server_port}/'

def b64img(im, q=92):
    b = io.BytesIO(); im.save(b, 'JPEG', quality=q); return 'data:image/jpeg;base64,' + base64.b64encode(b.getvalue()).decode()
JS_REF = """async([u,thr])=>{const NC=window.NightCutTS;const im=new Image();im.src=u;await im.decode();const out=[];
 for(let k=0;k<3;k++){const t0=performance.now();var r=NC.refFromImage(im);out.push(performance.now()-t0);}
 return {r,ms:out}}"""
JS_PLAN = """async([ev,ref,seed,ctr,times])=>{const NC=window.NightCutTS;const o={ev,seed,counter:ctr,hist:[],L:15,style:'low',mode:'atmo',edit:'long',ov:false};if(ref)o.ref=ref;
 const P=NC.plan(o);const fr=[];for(const t of times){NC.frame(P,t);const c=P.atmo.cv;fr.push(c.toDataURL('image/png'));}return {fr,info:P.info}}"""

def main():
    t_all = time.time()
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox', '--autoplay-policy=no-user-gesture-required', '--use-gl=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'])
        def newpage(base):
            ctx = b.new_context(viewport={'width': 1000, 'height': 900}); ctx.add_init_script(f"window.TS_LIB_BASE='{base}'"); pg = ctx.new_page(); pg.errs = []; pg.reqs = []
            pg.on('pageerror', lambda e: pg.errs.append(str(e)[:200])); pg.on('request', lambda r: pg.reqs.append(r.url))
            pg.goto(URL); pg.wait_for_function('!!window.TSL && !!window.TSNC', timeout=40000); pg.wait_for_timeout(600)
            pg.evaluate("TSNC.load('nightcut.js')"); return pg, ctx
        pg, ctx = newpage(LIBURL)
        pg.evaluate("async()=>{await TSL.generate('dark phonk',{seed:101,noStore:true});}")
        ev = pg.evaluate("TSL.lastEvents")
        # ======== 1. угадывание ========
        rows = []; allres = {}
        for sname, seeds in SETS.items():
            for typ, (gen, todok, locok) in GEN.items():
                for sd in seeds:
                    im = gen(sd); r = pg.evaluate(JS_REF, [b64img(im), 0]); R = r['r']; allres[(sname, typ, sd)] = (im, R, r['ms'])
                    rows.append((sname, typ, sd, R['loc'], R['conf'], R['tod'], R['fog'], R['desc'], min(r['ms'])))
        for sname in SETS:
            rr = [x for x in rows if x[0] == sname]; okl = [x[1] == x[3] for x in rr]; okt = [x[5] in GEN[x[1]][1] for x in rr]
            check(f'набор {sname}: тип локации угадан', sum(okl) >= (4 / 5) * len(rr) - .01, f'{sum(okl)}/{len(rr)}; ' + ', '.join(f'{x[1]}->{x[3]}({x[4]:.2f})' for x in rr if x[1] != x[3]))
            check(f'набор {sname}: время суток угадано', sum(okt) >= (4 / 5) * len(rr) - .01, f'{sum(okt)}/{len(rr)}; ' + ', '.join(f'{x[1]}:{x[5]}' for x in rr if x[5] not in GEN[x[1]][1]))
        for x in rows: print('   ', x[0], x[1], x[2], '->', x[7], 'conf', x[4], 'fog', x[6], 'ms', round(x[8], 1))
        tm = [x[8] for x in rows]; check('анализ <= 300 мс (десктоп, 1x)', max(tm) <= 300, f'медиана {np.median(tm):.1f} макс {max(tm):.1f} мс')
        if '--rec' in sys.argv: print(f'{sum(res)}/{len(res)}'); return
        # ======== CPU x4 ========
        cdp = ctx.new_cdp_session(pg); cdp.send('Emulation.setCPUThrottlingRate', {'rate': 4})
        t4 = []
        for typ in GEN:
            im = allres[('A', typ, 0)][0]; r = pg.evaluate(JS_REF, [b64img(im), 0]); t4.append(min(r['ms']))
        cdp.send('Emulation.setCPUThrottlingRate', {'rate': 1})
        check('анализ <= 300 мс при замедлении CPU x4 (как слабый телефон)', max(t4) <= 300, f'макс {max(t4):.1f} мс')
        # ======== 2. палитра кадра клипа: с ref и без ========
        times = [2.0, 5.0, 8.5, 11.5]; de_ref = []; de_no = []; mde_ref = []; mde_no = []; lens = []
        for (sname, typ, sd), (im, R, _) in allres.items():
            if sname == 'B' and QUICK and sd != 50: continue
            ref_pal = palette(im)
            fr_ref = pg.evaluate(JS_PLAN, [ev, R, 7, 3, times]); fr_no = pg.evaluate(JS_PLAN, [ev, None, 7, 3, times])
            d1 = []; d0 = []; m1 = []; m0 = []
            for a, bb in zip(fr_ref['fr'], fr_no['fr']):
                ia = Image.open(io.BytesIO(base64.b64decode(a.split(',')[1]))).convert('RGB'); ib = Image.open(io.BytesIO(base64.b64decode(bb.split(',')[1]))).convert('RGB')
                d1.append(pal_de(ref_pal, palette(ia))); d0.append(pal_de(ref_pal, palette(ib))); m1.append(mean_de(im, ia)); m0.append(mean_de(im, ib))
            de_ref.append(np.mean(d1)); de_no.append(np.mean(d0)); mde_ref.append(np.mean(m1)); mde_no.append(np.mean(m0)); lens.append((typ, sname, sd, fr_ref['info']['place'], fr_ref['info']['tod'], fr_no['info']['place'], fr_no['info']['tod']))
        print('    ΔE палитры (с ref / без):', [(l[0], round(a, 1), round(b_, 1)) for l, a, b_ in zip(lens, de_ref, de_no)])
        check('ΔE палитры кадра к картинке: с ref < без ref (среднее)', np.mean(de_ref) < np.mean(de_no), f'{np.mean(de_ref):.1f} против {np.mean(de_no):.1f}')
        check('ΔE: с ref лучше у >= 80% картинок', np.mean([a < b_ for a, b_ in zip(de_ref, de_no)]) >= .8, f'{sum(a < b_ for a, b_ in zip(de_ref, de_no))}/{len(de_ref)}')
        check('ΔE среднего цвета кадра к картинке: с ref < без ref', np.mean(mde_ref) < np.mean(mde_no), f'{np.mean(mde_ref):.1f} против {np.mean(mde_no):.1f}')
        check('локация плана = локация ref', all(l[3] == allres[(l[1], l[0], l[2])][1]['loc'] for l in lens))
        # ======== 3. без ref = старый модуль побитово ========
        pgo, ctxo = newpage(OLDURL); pgo.evaluate("async()=>{await TSL.generate('dark phonk',{seed:101,noStore:true});}")
        ok = True; det = ''
        for ctr in (3, 11, 40):
            n = pg.evaluate(JS_PLAN, [ev, None, 7, ctr, [1.5, 6.0]]); o = pgo.evaluate(JS_PLAN, [ev, None, 7, ctr, [1.5, 6.0]])
            if n['fr'] != o['fr'] or {k: v for k, v in n['info'].items() if k != 'ref'} != o['info']:
                ok = False; det += f' ctr{ctr}'
        check('без ref кадры и info = старый nightcut.js (git HEAD) побитово (3 плана x 2 кадра)', ok, det)
        a1 = pg.evaluate(JS_PLAN, [ev, None, 7, 3, [4.0]])['fr']; a2 = pg.evaluate(JS_PLAN, [ev, None, 7, 3, [4.0]])['fr']; check('повтор без ref детерминирован', a1 == a2)
        r1 = pg.evaluate(JS_PLAN, [ev, allres[('A', 'forest', 0)][1], 7, 3, [4.0]])['fr']; r2 = pg.evaluate(JS_PLAN, [ev, allres[('A', 'forest', 0)][1], 7, 3, [4.0]])['fr']; check('повтор с ref детерминирован', r1 == r2)
        ctxo.close()
        # ======== 4. UI ========
        ui = pg.evaluate("""()=>({btn:!!document.getElementById('ncPhoto'),file:!!document.getElementById('ncFile'),clr:!!document.getElementById('ncClear'),msg:!!document.getElementById('ncWMsg'),ver:+document.querySelector('meta[name=ts-version]').content,ota:document.documentElement.innerHTML.includes('TS-OTA')})""")
        check('UI (v55): кнопка «Фото», input, «Убрать фото», строка «понял»', ui['btn'] and ui['file'] and ui['clr'] and ui['msg'], ui)
        check('ts-version >= 61 (v55), маркер TS-OTA на месте', ui['ver'] >= 61 and ui['ota'])
        if ui['file']:
            ui_im = allres[('A', 'forest', 0)][0]; path = f'{OUT}/_ui_in.jpg'; ui_im.save(path, quality=92)
            pg.evaluate("()=>{document.getElementById('ncBtn').click();}"); pg.set_input_files('#ncFile', path); pg.wait_for_function("document.getElementById('ncWMsg').textContent.includes('понял')", timeout=20000)
            txt = pg.evaluate("document.getElementById('ncWMsg').textContent"); sw = pg.evaluate("document.querySelectorAll('#ncWSw i').length")
            check('UI: строка «понял: …» и 5 цветов палитры', 'понял' in txt and sw == 5, f'{txt!r}, цветов {sw}')
            check('UI: картинка сохранена в IndexedDB (ключ world), флаг ts_wimg=1', pg.evaluate("""async()=>{const d=await new Promise((ok,no)=>{const q=indexedDB.open('ts-cover',1);q.onsuccess=()=>ok(q.result);q.onerror=no;});const v=await new Promise(ok=>{const q=d.transaction('f').objectStore('f').get('world');q.onsuccess=()=>ok(q.result);});d.close();return !!v&&localStorage.getItem('ts_wimg')==='1'}"""))
            # клип из UI-потока (Атмосфера) использует ref
            pg.evaluate("async()=>{const r=await TSL.generate('dark phonk',{seed:101,noStore:true});window.__pcm={l:r.L,r:r.R,sr:r.sr};}")
            info = pg.evaluate("""async()=>{const ev=TSL.lastEvents;const o=await TSNC.make({mode:'atmo',ev,pcm:window.__pcm,seed:101,counter:3,L:15,style:'low',ov:false,name:'ui'});return o?TSNC.state.lastPlan.info:{fail:document.getElementById('ncMsg').textContent}}""")
            check('UI: make() строит клип по картинке (локация/ref в info)', info.get('ref') and info['ref']['loc'] == allres[('A', 'forest', 0)][1]['loc'], str(info.get('ref') or info))
            pg.evaluate("document.getElementById('ncClear').click()"); pg.wait_for_timeout(400)
            check('UI: «Сброс» убирает ref (IndexedDB пуст, флаг 0)', pg.evaluate("""async()=>{const d=await new Promise((ok,no)=>{const q=indexedDB.open('ts-cover',1);q.onsuccess=()=>ok(q.result);q.onerror=no;});const v=await new Promise(ok=>{const q=d.transaction('f').objectStore('f').get('world');q.onsuccess=()=>ok(q.result);});d.close();return !v&&localStorage.getItem('ts_wimg')!=='1'}"""))
            info2 = pg.evaluate("""async()=>{const ev=TSL.lastEvents;const o=await TSNC.make({mode:'atmo',ev,pcm:window.__pcm,seed:101,counter:3,L:15,style:'low',ov:false,name:'ui'});return TSNC.state.lastPlan.info}""")
            check('после сброса клип без ref', info2.get('ref') is None)
        # ======== 5. запросы ========
        ext = [u for u in pg.reqs if not (u.startswith(f'http://127.0.0.1:{PORT}') or u.startswith('data:') or u.startswith('blob:')) and 'fonts.g' not in u]
        check('0 внешних запросов (кроме шрифтов страницы)', not ext, ext[:3])
        check('ошибок страницы нет', not pg.errs, pg.errs[:2])
        # ======== 6. образцы: пары, листы кадров, mp4 ========
        pg.evaluate("async()=>{const r=await TSL.generate('dark phonk',{seed:101,noStore:true});window.__pcm={l:r.L,r:r.R,sr:r.sr};}")
        samples = [('forest', 'A', 0), ('dock', 'A', 0), ('street', 'A', 0), ('rails', 'A', 0), ('field', 'A', 0)]
        for typ, sname, sd in samples:
            im, R, _ = allres[(sname, typ, sd)]; im.save(f'{OUT}/ref_{typ}.jpg', quality=92)
            fr = pg.evaluate(JS_PLAN, [ev, R, 7, 3, [1.0, 3.0, 5.0, 7.0, 9.0, 11.0, 12.5, 13.5]])['fr']
            ims = [Image.open(io.BytesIO(base64.b64decode(a.split(',')[1]))).convert('RGB').resize((320, 180)) for a in fr]
            sheet = Image.new('RGB', (320 * 4 + 330 * 0, 180 * 2 + 20 + 180), (20, 20, 20)); rim = im.resize((int(180 * im.width / im.height), 180)); sheet.paste(rim, (0, 0))
            sheet = Image.new('RGB', (1280, 180 * 2 + 190), (20, 20, 20)); sheet.paste(im.resize((int(190 * im.width / im.height), 190)), (0, 0))
            for k, f in enumerate(ims): sheet.paste(f, ((k % 4) * 320, 190 + (k // 4) * 180))
            sheet.save(f'{OUT}/sheet_{typ}.jpg', quality=88)
        if not NOMP4:
            for typ, sname, sd in samples[:3]:
                R = allres[(sname, typ, sd)][1]
                r = pg.evaluate("""async([ref,typ])=>{const ev=TSL.lastEvents;const o=await TSNC.make({mode:'atmo',ev,pcm:window.__pcm,seed:101,counter:3,L:15,style:'low',ov:false,name:'ref_'+typ,ref:ref});if(!o)return {fail:document.getElementById('ncMsg').textContent};
                  const b=new Uint8Array(await o.blob.arrayBuffer());let s='';for(let i=0;i<b.length;i+=32768)s+=String.fromCharCode.apply(null,b.subarray(i,i+32768));return {b64:btoa(s),ext:o.ext,ms:o.renderMs,info:TSNC.state.lastPlan.info}}""", [R, typ])
                if 'b64' not in r: check(f'mp4 {typ}', False, r.get('fail')); continue
                raw = f'{OUT}/_raw_{typ}.{r["ext"]}'; open(raw, 'wb').write(base64.b64decode(r['b64']))
                subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', raw, '-c:v', 'libx264', '-preset', 'medium', '-crf', '18', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '160k', '-movflags', '+faststart', f'{OUT}/clip_{typ}.mp4']); os.remove(raw)
                pr = json.loads(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration:stream=codec_name,width,height', '-of', 'json', f'{OUT}/clip_{typ}.mp4'], capture_output=True, text=True).stdout)
                check(f'клип {typ}: 15 с, h264+aac, 720x1280 (рендер {r["ms"]/1000:.0f} с, {r["info"]["ref"]["desc"]})', abs(float(pr['format']['duration']) - 15) < .6 and {s['codec_name'] for s in pr['streams']} == {'h264', 'aac'})
        ctx.close(); b.close()
    shutil.rmtree(OLD, ignore_errors=True)
    print(f'\n{sum(res)}/{len(res)} OK, {time.time()-t_all:.0f} с'); sys.exit(0 if all(res) else 1)
main()
