#!/usr/bin/env python3
"""«Живое фото» (v52, app/lib/nc/livephoto.js): фото -> глубина (Depth Anything V2 Small ONNX, onnxruntime-web) -> камера въезжает в фото, звук = только свет.
Headless Chrome (swiftshader). Картинка — ТОЛЬКО локально (в репо/логи не кладётся): python3 tools/test_livephoto.py ФОТО.jpg [OUT=/home/claude/livephoto] [--quick] [--no-mp4]
Сеть: реальные адреса (jsDelivr для ORT, raw.githubusercontent для модели) перехватываются и отдаются с диска: ORT_DIR (по умолчанию /home/claude/livephoto/ort/package/dist,
 `npm pack onnxruntime-web@1.22.0` + распаковать), модель — app/lib/depth/dav2s_u8.onnx. Любой другой внешний адрес = провал.
Проверяет: глубина грузится (модель, без сети из кэша; нет сети и кэша -> запасная), время (1x и CPU x4), кадры не чёрные, нет временного шума (статичная камера = побитовые кадры,
 движение гладкое), параллакс (ближние пиксели сдвигаются сильнее дальних, optical flow), пульс света коррелирует с киком и не больше 8 % экспозиции, ускорение на хуке,
 30/60 с = один непрерывный план без скачков, UI («Живое фото» по умолчанию, «Процедурный мир» отдельно, строка «глубина: …»), ts-version, refFromImage = «улица, ночь»."""
import sys, os, io, json, math, base64, subprocess, threading, http.server, functools, time, shutil
import numpy as np
from PIL import Image
from playwright.sync_api import sync_playwright
import cv2
ARGS = [a for a in sys.argv[1:] if not a.startswith('--')]
IMG = os.path.abspath(ARGS[0]) if ARGS else '/home/claude/livephoto/user_ref1.jpg'
OUT = ARGS[1] if len(ARGS) > 1 else '/home/claude/livephoto'; QUICK = '--quick' in sys.argv; NOMP4 = '--no-mp4' in sys.argv
APP = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app')); REPO = os.path.dirname(APP)
ORT_DIR = os.environ.get('ORT_DIR', '/home/claude/livephoto/ort/package/dist'); MODEL = os.path.join(APP, 'lib', 'depth', 'dav2s_u8.onnx')
os.makedirs(OUT, exist_ok=True)
res = []
def check(n, ok, info=''):
    res.append(bool(ok)); print(('OK   ' if ok else 'FAIL ') + n + ('  ' + str(info) if info != '' else ''), flush=True)
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a, **k): pass
def serve(root):
    s = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=root)); threading.Thread(target=s.serve_forever, daemon=True).start(); return s
srv = serve(APP); PORT = srv.server_port; URL = f'http://127.0.0.1:{PORT}/index.html'; LIBURL = f'http://127.0.0.1:{PORT}/lib/'
b64 = lambda im: 'data:image/jpeg;base64,' + base64.b64encode(open(IMG, 'rb').read()).decode()
def dec(d): return np.asarray(Image.open(io.BytesIO(base64.b64decode(d.split(',')[1]))).convert('RGB'), np.float32)
def luma(a): return (.2126 * a[..., 0] + .7152 * a[..., 1] + .0722 * a[..., 2])

def main():
    t_all = time.time(); allowed_hits = []; ext_bad = []
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox', '--autoplay-policy=no-user-gesture-required', '--use-gl=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'])
        def newpage(online=True):
            ctx = b.new_context(viewport={'width': 1000, 'height': 900}); ctx.add_init_script(f"window.TS_LIB_BASE='{LIBURL}'"); pg = ctx.new_page(); pg.errs = []; pg.ext = []; pg.hits = []
            pg.on('pageerror', lambda e: pg.errs.append(str(e)[:200]))
            def route(r):
                u = r.request.url
                if not online: pg.hits.append(('blocked', u)); r.abort(); return
                if 'cdn.jsdelivr.net/npm/onnxruntime-web@' in u:
                    f = os.path.join(ORT_DIR, u.split('/dist/')[1]); pg.hits.append(('ort', os.path.basename(f))); r.fulfill(path=f, headers={'access-control-allow-origin': '*'})
                elif 'raw.githubusercontent.com/houlashdw/track-studio/main/app/lib/depth/dav2s_u8.onnx' in u: pg.hits.append(('model', 'dav2s_u8.onnx')); r.fulfill(path=MODEL, headers={'access-control-allow-origin': '*'})
                elif 'fonts.g' in u: r.abort()  # шрифты страницы — не наша загрузка
                else: pg.ext.append(u); r.abort()
            ctx.route(lambda u: not u.startswith('http://127.0.0.1') and not u.startswith('data:') and not u.startswith('blob:'), route)
            pg.goto(URL); pg.wait_for_function('!!window.TSL && !!window.TSNC', timeout=40000); pg.wait_for_timeout(600); return pg, ctx
        # ---------- ts-version, статическая часть ----------
        html = open(os.path.join(APP, 'index.html'), encoding='utf-8').read()
        import re
        ver = int(re.search(r'name="ts-version" content="(\d+)"', html).group(1)); head = subprocess.run(['git', 'show', 'HEAD:app/index.html'], cwd=REPO, capture_output=True, text=True).stdout
        hv = int(re.search(r'name="ts-version" content="(\d+)"', head).group(1)) if head else ver - 1
        check('ts-version увеличен, маркер TS-OTA на месте', ver >= hv and '<!-- TS-OTA -->' in html, f'{hv} -> {ver}')
        pg, ctx = newpage(True)
        # ---------- refFromImage ----------
        r = pg.evaluate("""async(u)=>{await TSNC.load('nightcut.js');const im=new Image();im.src=u;await im.decode();const r=window.NightCutTS.refFromImage(im);return {loc:r.loc,conf:r.conf,tod:r.tod,desc:r.desc,wat:r.feat.wat}}""", b64(0))
        check('refFromImage: «улица, ночь» (не «мостки, день»)', r['loc'] == 'street' and r['tod'] in ('night', 'blue', 'dusk'), r)
        # ---------- события трека ----------
        pg.evaluate("async()=>{const r=await TSL.generate('dark phonk',{seed:101,noStore:true});window.__pcm={l:r.L,r:r.R,sr:r.sr};}")
        ev = pg.evaluate("TSL.lastEvents"); hook = next((s['t0'] for s in ev['sections'] if 'hook' in s['name'].lower() or 'хук' in s['name'].lower()), 0)
        # ---------- 1. холодная загрузка: модель + ORT из «сети», только разрешённые адреса ----------
        JS_PREP = """async(u)=>{await TSNC.load('nightcut.js');await TSNC.load('livephoto.js');const NC=window.NightCutTS;const im=new Image();im.src=u;await im.decode();
           const t0=performance.now();const lv=await NC.live.prepare(im);window.__lv=lv;return {info:lv.info,wall:performance.now()-t0,cut:lv.cut,tris:lv.tris}}"""
        cold = pg.evaluate(JS_PREP, b64(0)); info = cold['info']
        check('глубина: модель загрузилась (Depth Anything V2 Small, uint8)', info['src'] == 'model' and not info['err'], f"{info['src']} err={info['err']} модель {info['modelMB']} МБ, ORT {info['ortMs']} мс, сессия {info['loadMs']} мс, инференс {info['runMs']} мс, всего {info['ms']} мс (холодно, десктоп 1x)")
        kinds = sorted({h[1] for h in pg.hits}); check('при первой загрузке сеть только ORT (jsDelivr) и модель; больше никуда', not pg.ext and set(kinds) == {'ort.wasm.min.js', 'ort-wasm-simd-threaded.mjs', 'ort-wasm-simd-threaded.wasm', 'dav2s_u8.onnx'}, f'{kinds} лишние={pg.ext}')
        check('модель <= 30 МБ', info['modelMB'] <= 30, info['modelMB'])
        dpng = pg.evaluate("window.__lv.depthCanvas.toDataURL('image/png')"); open(os.path.join(OUT, 'live_depth.png'), 'wb').write(base64.b64decode(dpng.split(',')[1]))
        d = np.asarray(Image.open(os.path.join(OUT, 'live_depth.png')).convert('L'), np.float32) / 255
        check('карта глубины осмысленна: низ кадра (тротуар) ближе центра (конец коридора)', d[-60:, :].mean() > d[130:200, 70:130].mean() + .25, f'низ {d[-60:, :].mean():.2f} центр {d[130:200, 70:130].mean():.2f}')
        # ---------- 2. из кэша без сети ----------
        pg.reload(); pg.wait_for_function('!!window.TSL && !!window.TSNC'); pg.wait_for_timeout(500); n_before = len(pg.hits)
        pg.unroute_all() if hasattr(pg, 'unroute_all') else None
        ctx.unroute_all(); ctx.route(lambda u: not u.startswith('http://127.0.0.1') and not u.startswith('data:') and not u.startswith('blob:'), lambda r: (pg.hits.append(('blocked', r.request.url)), r.abort()))
        warm = pg.evaluate(JS_PREP, b64(0)); wi = warm['info']; blocked = [h for h in pg.hits if h[0] == 'blocked']
        check('без сети (кэш Cache API): модель работает, сеть не трогали', wi['src'] == 'model' and not wi['net'] and not blocked, f"{wi['src']} net={wi['net']} blocked={blocked[:2]} всего {wi['ms']} мс (сессия {wi['loadMs']}, инференс {wi['runMs']})")
        # ---------- 3. CPU x4 ----------
        cdp = ctx.new_cdp_session(pg); cdp.send('Emulation.setCPUThrottlingRate', {'rate': 4})
        t4 = pg.evaluate(JS_PREP, b64(0))['info']; cdp.send('Emulation.setCPUThrottlingRate', {'rate': 1})
        check('глубина (кэш) на слабом телефоне (CPU x4) <= 5 с на инференс; всего <= ~8 с', t4['runMs'] <= 5000 and t4['ms'] <= 8000, f"инференс {t4['runMs']} мс, всего {t4['ms']} мс (сессия уже в памяти)")
        # холодная сессия при x4 (новая страница, кэш уже есть в контексте)
        pg.reload(); pg.wait_for_function('!!window.TSL && !!window.TSNC'); cdp = ctx.new_cdp_session(pg); cdp.send('Emulation.setCPUThrottlingRate', {'rate': 4})
        t4c = pg.evaluate(JS_PREP, b64(0))['info']; cdp.send('Emulation.setCPUThrottlingRate', {'rate': 1})
        print(f"   [инфо] CPU x4, новая страница, всё из кэша: сессия {t4c['loadMs']} мс, инференс {t4c['runMs']} мс, всего {t4c['ms']} мс")
        check('CPU x4, первая глубина после запуска приложения (из кэша) <= 12 с всего', t4c['ms'] <= 12000, t4c['ms'])
        # ---------- 4. запасная глубина (нет сети и нет кэша) ----------
        pgf, ctxf = newpage(False)
        fb = pgf.evaluate(JS_PREP, b64(0))['info']; check('нет сети и кэша: запасная глубина, без ошибок', fb['src'] == 'fallback' and not pgf.errs, f"{fb['src']} {fb['ms']} мс err={fb['err'][:50] if fb['err'] else None}")
        # ---------- 5. кадры (модель) ----------
        pg.evaluate(JS_PREP, b64(0))
        JS_PLAN = """async([seed,L,evx,mod])=>{const NC=window.NightCutTS,ev=evx||TSL.lastEvents;const P=NC.plan({mode:'live',live:window.__lv,ev,seed,L,counter:0});
          if(mod){if(mod.D!=null)P.D=mod.D;if(mod.drift!=null)P.drift=mod.drift;if(mod.stepHz!=null)P.stepHz=mod.stepHz;if(mod.silent){P.kick=[];P.snare=[];P.b808=[];}}window.__P=P;return {info:P.info,L:P.L,hookT:P.hookT}}"""
        JS_FR = """async(ts)=>{const NC=window.NightCutTS,P=window.__P,o=[];for(const t of ts){NC.frame(P,t);o.push(NC.canvas.toDataURL('image/png'));}return o}"""
        pl = pg.evaluate(JS_PLAN, [7, 15, None, None]); hookT = pl['hookT']
        ts = [.2, 1.0, 3.0, 6.0, 9.0, 12.0, 14.0, 14.8]; frs = [dec(x) for x in pg.evaluate(JS_FR, ts)]
        cut, tris = pg.evaluate('[window.__lv.cut,window.__lv.tris]')
        check('разрывов по глубине (вырезанные квады) мало, сетка ~139 тыс. треугольников', .0003 < cut < .08 and 100000 < tris < 140000, f'cut {cut:.4f} tris {tris}')
        lm = [luma(f).mean() for f in frs]; sd = [luma(f).std() for f in frs]
        src = np.asarray(Image.open(IMG).convert('RGB').resize((720, 1280)), np.float32); sl = luma(src)
        check('кадры не чёрные; контраст (разброс яркости) выше, чем у самого фото', min(lm[1:-1]) > 18 and min(sd[1:-1]) >= 1.15 * sl.std() and min(lm[1:-1]) >= .9 * sl.mean(), f'яркость {[round(x) for x in lm]} (фото {sl.mean():.0f}) разброс {[round(x) for x in sd]} (фото {sl.std():.0f})')
        check('фейд-ин/аут от чёрного (первый/последний кадр темнее)', lm[0] < lm[2] * .8 and lm[-1] < lm[2] * .8, f'{lm[0]:.0f} {lm[-1]:.0f} против {lm[2]:.0f}')
        sheet = Image.new('RGB', (len(frs) * 216, 384))
        for i, f in enumerate(frs): sheet.paste(Image.fromarray(f.astype(np.uint8)).resize((216, 384)), (i * 216, 0))
        sheet.save(os.path.join(OUT, 'live_frames.png'))
        # ---------- 6. нет временного шума ----------
        pg.evaluate(JS_PLAN, [7, 15, None, {'D': 0, 'drift': 0, 'stepHz': 0, 'silent': True}])
        a, a2, a3 = [dec(x) for x in pg.evaluate(JS_FR, [4.0, 4.0 + 1 / 30, 4.0 + 2 / 30])]
        check('статичная камера: соседние кадры побитово равны (нет зерна/ряби по времени)', np.abs(a - a2).max() == 0 and np.abs(a2 - a3).max() == 0, f'макс разность {np.abs(a - a2).max()}')
        pg.evaluate(JS_PLAN, [7, 15, None, {'silent': True}])
        seq = [dec(x) for x in pg.evaluate(JS_FR, [5.0 + i / 30 for i in range(9)])]; d1 = [np.abs(seq[i + 1] - seq[i]).mean() for i in range(8)]
        cam = np.array(pg.evaluate("()=>{const NC=window.NightCutTS,P=window.__P,o=[];for(let i=0;i<=P.L*30;i++){const c=NC.live.camAt(P,i/30);o.push([c.x,c.y,c.z,c.yaw,c.pitch]);}return o}"))
        v1 = np.abs(np.diff(cam[:, :3], axis=0)).max(axis=1); v2 = np.abs(np.diff(cam[:, :3], 2, axis=0)).max(axis=1)
        check('движение гладкое: путь камеры без рывков, шаг кадра мал (ускорение << скорости), кадры без скачков', v2.max() < .0006 and v1.max() < .008 and np.mean(d1) < 6 and max(d1) < 1.6 * np.mean(d1), f'шаг камеры макс {v1.max():.4f}, ускорение макс {v2.max():.5f}, разность кадров {np.mean(d1):.2f} (макс {max(d1):.2f})')
        # ---------- 7. параллакс: боковой дрейф, optical flow по глубине ----------
        def matches(camjs, t0, t1):  # ORB-совпадения между двумя кадрами при заданном движении камеры -> [(x, y, dx, dy)]
            pg.evaluate(JS_PLAN, [7, 15, None, {'silent': True}]); pg.evaluate("(f)=>{window.__P.camFn=new Function('t','return ('+f+')')}", camjs)
            f0, f1 = [dec(x) for x in pg.evaluate(JS_FR, [t0, t1])]; g0 = cv2.cvtColor(f0.astype(np.uint8), cv2.COLOR_RGB2GRAY); g1 = cv2.cvtColor(f1.astype(np.uint8), cv2.COLOR_RGB2GRAY)
            orb = cv2.ORB_create(4000, fastThreshold=3, edgeThreshold=15); k0, d0 = orb.detectAndCompute(g0, None); k1, d1 = orb.detectAndCompute(g1, None)
            m = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True).match(d0, d1); out = []
            for q in m:
                a_, b_ = k0[q.queryIdx].pt, k1[q.trainIdx].pt
                if q.distance < 40 and abs(b_[0] - a_[0]) < 60 and abs(b_[1] - a_[1]) < 60: out.append((a_[0], a_[1], b_[0] - a_[0], b_[1] - a_[1]))
            return np.array(out)
        dg = cv2.resize(d, (720, 1280)); dep = lambda M: dg[np.clip(M[:, 1].astype(int), 0, 1279), np.clip(M[:, 0].astype(int), 0, 719)]
        M = matches('{x:t*.012,y:0,z:0,yaw:0,pitch:0,u:0}', 4.0, 5.0); dd = dep(M); nr = np.abs(M[dd > .4, 2]); fr_ = np.abs(M[dd < .2, 2])
        check('параллакс (боковой сдвиг камеры): ближние точки сдвигаются сильнее дальних', len(nr) >= 5 and len(fr_) > 20 and np.median(nr) > 1.3 * np.median(fr_), f'ближние {np.median(nr):.2f} px (n={len(nr)}), дальние {np.median(fr_):.2f} px (n={len(fr_)})')
        M = matches('{x:0,y:0,z:t*.05,yaw:0,pitch:0,u:0}', 2.0, 3.0); dd = dep(M); rx, ry = M[:, 0] - 360, M[:, 1] - 560; rn = np.hypot(rx, ry) + 1e-3; rad = (M[:, 2] * rx + M[:, 3] * ry) / rn; sel = rn > 120
        a1 = rad[sel & (dd > .4)]; a2 = rad[sel & (dd < .25)]
        check('въезд вглубь: точки расходятся от центра, у ближних сильнее, чем у дальних', len(a1) >= 5 and len(a2) > 15 and np.median(rad[sel]) > .3 and np.median(a1) > np.median(a2), f'радиальный сдвиг {np.median(rad[sel]):.2f} px; ближние {np.median(a1):.2f} (n={len(a1)}) дальние {np.median(a2):.2f} (n={len(a2)})')
        # ---------- 8. пульс света ----------
        kv = [[0.5 + i * .5, .9] for i in range(0, 28)]; sn = [[1.0 + i, .85] for i in range(0, 14)]
        evx = {'seed': 5, 'dur': 30, 'bpm': 120, 'kick': kv, 'snare': sn, 'b808': [], 'hat': [], 'sections': [{'name': 'verse', 't0': 0, 't1': 30}], 'fx': []}
        pg.evaluate(JS_PLAN, [5, 15, evx, {'D': 0, 'drift': 0, 'stepHz': 0}])
        T = [1.0 + i / 30 for i in range(0, 150)]; fr = pg.evaluate("""async(ts)=>{const NC=window.NightCutTS,P=window.__P,o=[];for(const t of ts){NC.frame(P,t);const g=NC.canvas.getContext('2d').getImageData(0,0,720,1280).data;let s=0;for(let i=0;i<g.length;i+=16)s+=.2126*g[i]+.7152*g[i+1]+.0722*g[i+2];o.push(s/(g.length/16));}return o}""", T)
        w0 = pg.evaluate("window.__P.w0"); env = np.array([max([min(1.3, v) * math.exp(-(t + w0 - k) / .11) for k, v in kv if 0 <= t + w0 - k <= .4] + [0]) for t in T])
        sig = np.array(fr); rel = (sig.max() - sig.min()) / sig.mean(); c = np.corrcoef(sig - np.mean(sig), env - env.mean())[0, 1]
        check('пульс света коррелирует с кик (яркость кадра)', c > .6, f'корреляция {c:.2f}')
        check('экспозиция пульсирует мягко: размах яркости кадра <= 8 %', rel <= .08, f'размах {rel * 100:.1f} % средней яркости')
        sp = pg.evaluate("async()=>{const NC=window.NightCutTS,P=window.__P;NC.frame(P,3.0);const a=NC.canvas.getContext('2d').getImageData(0,0,720,1280).data;NC.frame(P,3.0+.06);const b2=NC.canvas.getContext('2d').getImageData(0,0,720,1280).data;return [P._st.pk,P._st.expo,P._st.glow]}")
        # ---------- 9. хук: ускорение въезда ----------
        pg.evaluate(JS_PLAN, [7, 15, None, None]); cm = pg.evaluate("""()=>{const NC=window.NightCutTS,P=window.__P,o=[];for(let t=0.2;t<P.L-.3;t+=.1){const a=NC.live.camAt(P,t).u,b2=NC.live.camAt(P,t+.1).u;o.push([t,(b2-a)/.1]);}return {s:o,h:P.hookT}}""")
        sv = np.array(cm['s']); hk = cm['h']; sp_h = sv[(sv[:, 0] > hk + 1.4) & (sv[:, 0] < hk + 4)][:, 1].mean() if hk > 0 else 0; sp_b = sv[(sv[:, 0] < max(0.2, hk - .5))][:, 1].mean() if hk > .8 else sv[-10:, 1].mean()
        check('на хуке въезд плавно ускоряется (>= 1.3x)', hk > .8 and sp_h > 1.3 * sp_b, f'хук {hk:.1f} с: скорость {sp_h:.3f} против {sp_b:.3f}')
        # ---------- 10. 30/60 с: один непрерывный план ----------
        for Lq in ([30] if QUICK else [30, 60]):
            pl = pg.evaluate(JS_PLAN, [7, Lq, None, None]); st = pg.evaluate("""()=>{const NC=window.NightCutTS,P=window.__P;let mx=0,pv=null,mono=true,pu=-1;const xs=[];for(let i=0;i<=P.L*30;i++){const c=NC.live.camAt(P,i/30);if(c.u<pu-1e-9)mono=false;pu=c.u;if(pv)mx=Math.max(mx,Math.hypot(c.x-pv.x,c.y-pv.y,c.z-pv.z));pv=c;xs.push(c.z);}return {mx,mono,shots:P.shots.length,zmax:Math.max(...xs),zend:xs[xs.length-1]}}""")
            fr6 = [dec(x) for x in pg.evaluate(JS_FR, [Lq * .25 + i / 30 for i in range(4)] + [Lq * .6 + i / 30 for i in range(4)])]; dd = [np.abs(fr6[i + 1] - fr6[i]).mean() for i in range(3)] + [np.abs(fr6[5 + i] - fr6[4 + i]).mean() for i in range(3)]
            check(f'{Lq} с: один план, камера непрерывна (шаг за кадр мал, u монотонно), без скачков кадров', st['shots'] == 1 and st['mono'] and st['mx'] < .02 and max(dd) < 8, f"шагов {st['shots']}, макс шаг {st['mx']:.4f}, ход z до {st['zmax']:.2f} -> {st['zend']:.2f}, разность кадров {max(dd):.1f}")
        # ---------- 11. UI + клип ----------
        UIinit = pg.evaluate("""()=>{const m=document.getElementById('ncMode'),p=document.getElementById('ncPhoto'),q=document.getElementById('ncPMode');return {opts:[...m.options].map(o=>o.value),photo:p&&p.textContent,pm:q?[...q.options].map(o=>o.value):[],world:!!document.getElementById('ncWorld')}}""")
        check('UI (v55): одна кнопка «Фото», переключатель «Фото: Живое → проход / Только живое / Только мир», отдельной кнопки мира нет', UIinit['photo'] == 'Фото' and UIinit['pm'] == ['p2w', 'live', 'world'] and 'live' not in UIinit['opts'] and not UIinit['world'], UIinit)
        pg.set_input_files('#ncFile', IMG); pg.wait_for_timeout(3500)
        ui = pg.evaluate("""()=>({mode:document.getElementById('ncPMode').value,ls:localStorage.getItem('ts_ncm'),prow:!document.getElementById('ncPRow').hidden,wimg:localStorage.getItem('ts_wimg'),limg:localStorage.getItem('ts_limg'),clr:!document.getElementById('ncClear').hidden,msg:document.getElementById('ncMsg').textContent})""")
        check('UI (v55): загрузка фото = живое фото + мир по картинке, режим по умолчанию «Живое → проход»', ui['mode'] == 'p2w' and ui['limg'] == '1' and ui['wimg'] == '1' and ui['clr'] and ui['prow'], ui)
        pg.evaluate("async()=>{const r=await TSL.generate('dark phonk',{seed:101,noStore:true});window.__pcm={l:r.L,r:r.R,sr:r.sr};}")
        t0 = time.time(); r = pg.evaluate("""async(args)=>{const ev=TSL.lastEvents;const o=await TSNC.make({mode:'live',ev,pcm:window.__pcm,seed:101,counter:0,L:15,name:'livetest',ov:false});if(!o)return {fail:document.getElementById('ncMsg').textContent};
            const buf=new Uint8Array(await o.blob.arrayBuffer());let t='';for(let i=0;i<buf.length;i+=32768)t+=String.fromCharCode.apply(null,buf.subarray(i,i+32768));
            return {ext:o.ext,size:o.blob.size,ms:o.renderMs,dur:o.dur,w:o.w,h:o.h,msg:document.getElementById('ncMsg').textContent,depth:document.getElementById('ncDepth').textContent,plan:o.plan,b64:btoa(t)}}""", None)
        if 'fail' in r:
            check('клип 15 с собран (экспорт)', False, r)
        else:
            vid = os.path.join(OUT, 'live_raw.' + r['ext']); open(vid, 'wb').write(base64.b64decode(r['b64']))
            pr = json.loads(subprocess.run(['ffprobe', '-v', 'error', '-show_streams', '-of', 'json', vid], capture_output=True, text=True).stdout); vs = [s for s in pr['streams'] if s['codec_type'] == 'video'][0]; au = [s for s in pr['streams'] if s['codec_type'] == 'audio']
            check('клип 15 с: 720x1280, 30 fps, есть звук', vs['width'] == 720 and vs['height'] == 1280 and abs(float(vs.get('duration', 15)) - 15) < .6 and eval(vs['r_frame_rate']) == 30 and au, f"{r['ext']} {r['size'] / 1048576:.1f} МБ, рендер {r['ms'] / 1000:.1f} с; {vs['codec_name']}")
            check('строка статуса: «глубина: модель/запасная, N с»', r['depth'].startswith('глубина: ') and 'с' in r['depth'] and r['msg'].startswith('Готово: живое фото'), r['depth'] + ' | ' + r['msg'])
            if not NOMP4:
                mp4 = os.path.join(OUT, 'live_user_ref1_15s.mp4'); subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', vid, '-c:v', 'libx264', '-crf', '18', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '160k', '-movflags', '+faststart', mp4], check=True)
                q = json.loads(subprocess.run(['ffprobe', '-v', 'error', '-show_streams', '-of', 'json', mp4], capture_output=True, text=True).stdout); print('   mp4:', [(s['codec_name'], s.get('duration')) for s in q['streams']])
                check('образец mp4 (h264+aac, перекодирован из экспорта Chrome for Testing: в нём нет AAC-энкодера)', {s['codec_name'] for s in q['streams']} == {'h264', 'aac'})
        # убрать фото
        pg.evaluate("document.getElementById('ncClear').click()"); pg.wait_for_timeout(300); ui2 = pg.evaluate("()=>({limg:localStorage.getItem('ts_limg'),mode:document.getElementById('ncMode').value})")
        check('UI: «Убрать фото» чистит и возвращает режим «Атмосфера»', ui2['limg'] == '0' and ui2['mode'] == 'atmo', ui2)
        # процедурный мир отдельно: режим атмосфера по-прежнему принимает «мир по картинке»
        pg.set_input_files('#ncFile', IMG); pg.wait_for_timeout(1500); wm = pg.evaluate("()=>({w:localStorage.getItem('ts_wimg'),t:document.getElementById('ncWTxt').textContent,m:document.getElementById('ncMode').value})")
        check('после «Убрать» и новой загрузки мир по картинке разобран (строка «понял»)', wm['w'] == '1' and wm['m'] == 'atmo' and 'понял' in wm['t'], wm)
        check('ошибок страницы нет', not pg.errs and not pgf.errs, (pg.errs + pgf.errs)[:3])
        b.close()
    print(f'\n{sum(res)}/{len(res)} OK, {time.time() - t_all:.0f} с'); sys.exit(0 if all(res) else 1)
main()
