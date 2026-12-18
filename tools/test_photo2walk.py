#!/usr/bin/env python3
"""«Живое фото → проход» (v55): app/lib/nc/nightcut.js (mode:'p2w') + livephoto.js. Первые ~2,6 с — живое фото (глубина DAV2), затем кроссфейд по глубине (1 с: дальнее уже 3D, ближнее ещё фото)
в процедурный мир по той же картинке (NC.sceneFromImage: стартовая поза/FOV/точка схода = снимка), дальше игрок идёт вглубь (камера fps) до конца клипа.
python3 tools/test_photo2walk.py [OUT=/home/claude/ufb/p2w] [--photos a.jpg,b.jpg] [--quick] [--no-mp4]
Фото пользователя — ТОЛЬКО локально (по умолчанию /home/claude/ufb/ref2.jpg и /home/claude/livephoto/user_ref1.jpg), в репо/логи не кладётся.
Сеть: ORT и модель отдаются с диска (ORT_DIR, app/lib/depth/dav2s_u8.onnx), любой другой внешний адрес = провал.
Проверки: сцена по фото разобрана (класс/уверенность), первые кадры похожи на фото (SSIM, края), переход без чёрных кадров и рывков яркости (>15 % между соседними кадрами),
после перехода камера проходит >=10 м, без столкновений, статичный кадр без временного шума (два рендера побитово равны), мир с той же точки похож на фото (IoU рёбер, ΔE), 0 внешних запросов.
Образцы: 15-с mp4 (h264+aac, звук — синтетический кик/снейр в такт кадров), лист кадров, сравнение «фото | мир с той же точки»."""
import sys, os, io, json, math, base64, subprocess, threading, http.server, functools, time, shutil, tempfile, wave
import numpy as np, cv2
from PIL import Image
from playwright.sync_api import sync_playwright
ARGS = [a for a in sys.argv[1:] if not a.startswith('--')]
OUT = ARGS[0] if ARGS else '/home/claude/ufb/p2w'; QUICK = '--quick' in sys.argv; NOMP4 = '--no-mp4' in sys.argv
PH = ['/home/claude/ufb/ref2.jpg', '/home/claude/livephoto/user_ref1.jpg']
if '--photos' in sys.argv: PH = sys.argv[sys.argv.index('--photos') + 1].split(',')
PH = [p for p in PH if os.path.exists(p)]
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); NCDIR = os.path.join(REPO, 'app', 'lib', 'nc')
ORT_DIR = os.environ.get('ORT_DIR', '/home/claude/livephoto/ort/package/dist'); MODEL = os.path.join(REPO, 'app', 'lib', 'depth', 'dav2s_u8.onnx')
os.makedirs(OUT, exist_ok=True); res = []
def check(n, ok, info=''):
    res.append(bool(ok)); print(('OK   ' if ok else 'FAIL ') + n + ('  ' + str(info) if info != '' else ''), flush=True)
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a, **k): pass
TMP = tempfile.mkdtemp(prefix='p2w_', dir='/home/claude/ufb' if os.path.isdir('/home/claude/ufb') else None)
os.symlink(NCDIR, os.path.join(TMP, 'nc'))
open(os.path.join(TMP, 'new.html'), 'w').write('<!doctype html><meta charset=utf-8><body><script src="nc/nightcut.js"></script><script src="nc/livephoto.js"></script>')
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=TMP)); threading.Thread(target=srv.serve_forever, daemon=True).start(); BASE = f'http://127.0.0.1:{srv.server_port}/'
EV = "const ev={dur:60,bpm:120,seed:7,kick:[],snare:[],hat:[],b808:[],fx:[],lead:[],sections:[{name:'verse',t0:0,t1:20},{name:'hook',t0:20,t1:60}],palette:{profile:'experimental'}};for(let i=0;i<120;i++){ev.kick.push([i*.5,1]);if(i%2)ev.snare.push([i*.5,.9]);ev.hat.push([i*.25,.5]);if(i%4===0)ev.b808.push([i*.5,.6,40,.9]);}"
def dec(d): return np.asarray(Image.open(io.BytesIO(base64.b64decode(d.split(',')[1]))).convert('RGB'))
def edges(a, w=144):
    g = cv2.cvtColor(cv2.resize(a, (w, int(a.shape[0] * w / a.shape[1])), interpolation=cv2.INTER_AREA), cv2.COLOR_RGB2GRAY).astype(np.float32); g = cv2.GaussianBlur(g, (0, 0), 1.0)
    mg = np.hypot(cv2.Sobel(g, cv2.CV_32F, 1, 0), cv2.Sobel(g, cv2.CV_32F, 0, 1)); return mg > np.percentile(mg, 88)
def edge_iou(a, b):
    ea, eb = edges(a), edges(b); hh = min(ea.shape[0], eb.shape[0]); ea, eb = ea[:hh], eb[:hh]; k = np.ones((5, 5), np.uint8); da, db = cv2.dilate(ea.astype(np.uint8), k) > 0, cv2.dilate(eb.astype(np.uint8), k) > 0
    return float(((ea & db).sum() + (eb & da).sum()) / max(1, ea.sum() + eb.sum()))
def pal(a, k=5):
    s = cv2.resize(a, (48, 85), interpolation=cv2.INTER_AREA); lab = cv2.cvtColor(s, cv2.COLOR_RGB2LAB).reshape(-1, 3).astype(np.float32)
    _, lb, c = cv2.kmeans(lab, k, None, (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 1.0), 3, cv2.KMEANS_PP_CENTERS); return c, np.bincount(lb.ravel(), minlength=k) / len(lb)
def dE(a, b):
    ca, wa = pal(a); cb, wb = pal(b); t = 0
    for c, w in zip(ca, wa): t += w * np.min(np.linalg.norm(cb - c, axis=1))
    for c, w in zip(cb, wb): t += w * np.min(np.linalg.norm(ca - c, axis=1))
    return float(t / 2)
def ssim(a, b):  # SSIM по яркости, гауссово окно 7, на 180x320
    A = cv2.cvtColor(cv2.resize(a, (180, 320), interpolation=cv2.INTER_AREA), cv2.COLOR_RGB2GRAY).astype(np.float64); B = cv2.cvtColor(cv2.resize(b, (180, 320), interpolation=cv2.INTER_AREA), cv2.COLOR_RGB2GRAY).astype(np.float64)
    g = lambda x: cv2.GaussianBlur(x, (0, 0), 1.5); C1, C2 = (.01 * 255) ** 2, (.03 * 255) ** 2; ma, mb = g(A), g(B); va, vb, cab = g(A * A) - ma * ma, g(B * B) - mb * mb, g(A * B) - ma * mb
    return float((((2 * ma * mb + C1) * (2 * cab + C2)) / ((ma * ma + mb * mb + C1) * (va + vb + C2))).mean())
def cover(path):  # кроп 9:16 «как у приложения»
    im = Image.open(path).convert('RGB'); w, h = im.size; ta = 9 / 16
    if w / h > ta: cw = int(h * ta); im = im.crop(((w - cw) // 2, 0, (w - cw) // 2 + cw, h))
    else: ch = int(w / ta); im = im.crop((0, (h - ch) // 2, w, (h - ch) // 2 + ch))
    return np.asarray(im.resize((720, 1280), Image.LANCZOS))
def synth_wav(path, kick, snare, n=44100 * 15, sr=44100):
    y = np.zeros(n, np.float32)
    for tk in kick:
        i0 = int(tk * sr); L = min(int(.25 * sr), n - i0)
        if L > 0: tt = np.arange(L) / sr; y[i0:i0 + L] += (np.sin(2 * np.pi * (50 + 90 * np.exp(-tt * 25)) * tt) * np.exp(-tt * 9)).astype(np.float32) * .6
    for tk in snare:
        i0 = int(tk * sr); L = min(int(.12 * sr), n - i0)
        if L > 0: y[i0:i0 + L] += (np.random.RandomState(1).randn(L) * np.exp(-np.arange(L) / sr * 30)).astype(np.float32) * .25
    w = wave.open(path, 'wb'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes((np.clip(y, -1, 1) * 32000).astype(np.int16).tobytes()); w.close()
def main():
    t_all = time.time()
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox', '--use-gl=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'])
        for ph in PH:
            nm = os.path.splitext(os.path.basename(ph))[0]; print(f'\n=== {nm} ===', flush=True)
            ctx = b.new_context(viewport={'width': 800, 'height': 600}); pg = ctx.new_page(); pg.errs = []; pg.ext = []; pg.hits = []
            pg.on('pageerror', lambda e: pg.errs.append(str(e)[:200])); pg.on('console', lambda m: (pg.errs.append(m.text[:200]) if m.type == 'error' and 'favicon' not in m.text and '404' not in m.text else None))
            def mkroute(pg):
              def route(r):
                u = r.request.url
                if u.startswith(('http://127.0.0.1', 'data:', 'blob:')): r.continue_(); return
                if 'cdn.jsdelivr.net/npm/onnxruntime-web@' in u: f = os.path.join(ORT_DIR, u.split('/dist/')[1]); pg.hits.append(os.path.basename(f)); r.fulfill(path=f, headers={'access-control-allow-origin': '*'})
                elif 'raw.githubusercontent.com/houlashdw/track-studio/main/app/lib/depth/dav2s_u8.onnx' in u: pg.hits.append('model'); r.fulfill(path=MODEL, headers={'access-control-allow-origin': '*'})
                else: pg.ext.append(u); r.abort()
              return route
            ctx.route('**/*', mkroute(pg))
            pg.goto(BASE + 'new.html'); pg.wait_for_function('!!window.NightCutTS&&!!window.NightCutTS.live', timeout=30000)
            u = 'data:image/jpeg;base64,' + base64.b64encode(open(ph, 'rb').read()).decode()
            info = pg.evaluate("""async(u)=>{const NC=window.NightCutTS;""" + EV + """const im=new Image();im.src=u;await im.decode();
              const t0=performance.now();const ref=NC.refFromImage(im);const sc=NC.sceneFromImage(im,{});if(sc.ok){try{NC.sceneCalibrate(sc);}catch(e){}ref.scene=sc;ref.desc=sc.desc;}
              const t1=performance.now();const lv=await NC.live.prepare(im,{});const t2=performance.now();
              window.__ev=ev;window.__sc=sc;window.__ref=ref;window.__lv=lv;window.__im=im;
              const P=NC.plan({ev,seed:'p2w_'+Math.round(u.length%997),counter:0,L:15,mode:'p2w',live:lv,ref,cam:'fps',hand:'none'});window.__P=P;
              return {ok:sc.ok,conf:sc.conf,desc:sc.desc,left:sc.left.cls,right:sc.right.cls,floor:sc.floor.cls,top:sc.top.cls,bend:sc.bend,pend:sc.pend,lamps:sc.lamps.length,depth:lv.info.src,depthMs:lv.info.ms,sceneMs:Math.round(t1-t0),
                L:P.L,hookT:P.hookT,place:P.info.place,p2w:P.info.p2w,kick:P.kick.map(x=>x[0]),snare:P.snare.map(x=>x[0])}}""", u)
            print('  ', json.dumps({k: v for k, v in info.items() if k not in ('kick', 'snare')}, ensure_ascii=False), flush=True)
            check(f'{nm}: сцена по фото разобрана (ok, уверенность ≥ .33), мир — photo', info['ok'] and info['conf'] >= .33 and info['place'] == 'photo', (info['ok'], info['conf'], info['place']))
            check(f'{nm}: глубина — модель DAV2', info['depth'] == 'model', info['depth'])
            # ---- сравнение «фото | мир с той же точки» (кроп 9:16 + портретная модель) ----
            cmp_ = pg.evaluate("""()=>{const NC=window.NightCutTS,sc=window.__sc;if(!sc.ok)return null;const fr=NC.sceneFrame(sc,{res:2,seed:'cmp'});return fr.cv.toDataURL('image/png')}""")
            if cmp_:
                G = dec(cmp_); A = np.asarray(Image.open(ph).convert('RGB')); Ah = cv2.resize(A, (G.shape[1], G.shape[0]), interpolation=cv2.INTER_AREA)
                Image.fromarray(np.concatenate([Ah, np.full((G.shape[0], 8, 3), 20, np.uint8), G], 1)).save(os.path.join(OUT, f'{nm}_photo_vs_world.png'))
                ei, de = edge_iou(Ah, G), dE(Ah, G); print(f'   мир с той же точки: IoU рёбер {ei:.2f}, ΔE палитры {de:.1f}', flush=True)
                check(f'{nm}: мир с той же точки похож на фото (IoU рёбер ≥ .45, ΔE ≤ 25)', ei >= .45 and de <= 25, (round(ei, 2), round(de, 1)))
            # ---- кадры клипа ----
            fd = os.path.join(TMP, 'fr_' + nm); os.makedirs(fd, exist_ok=True); t0 = time.time(); NF = 150 if QUICK else 450
            for k in range(0, NF, 30):
                arr = pg.evaluate("(k)=>{const NC=window.NightCutTS,o=[];for(let i=k;i<k+30;i++){NC.frame(window.__P,i/30);o.push(NC.canvas.toDataURL('image/jpeg',.92));}return o}", k)
                for j, d in enumerate(arr): open(os.path.join(fd, f'{k + j:04d}.jpg'), 'wb').write(base64.b64decode(d.split(',')[1]))
            print(f'   рендер {NF} кадров: {time.time() - t0:.0f} с', flush=True)
            T0, T = info['p2w']['T0'], info['p2w']['T']
            fr = [np.asarray(Image.open(os.path.join(fd, f'{i:04d}.jpg')).convert('RGB')) for i in range(NF)]
            Lm = np.array([cv2.cvtColor(cv2.resize(f, (90, 160), interpolation=cv2.INTER_AREA), cv2.COLOR_RGB2GRAY).mean() for f in fr])
            cr = cover(ph); s0 = ssim(fr[15], cr); e0 = edge_iou(fr[15], cr)
            check(f'{nm}: первые кадры похожи на фото (SSIM ≥ .55, рёбра ≥ .6)', s0 >= .55 and e0 >= .6, (round(s0, 2), round(e0, 2)))
            i_a, i_b = int(T0 * 30) - 3, int((T0 + T) * 30) + 6
            iend = min(len(Lm) - 1, int((info['L'] - 2.6) * 30))  # дальше — финальное затемнение клипа
            dl = np.abs(np.diff(Lm)) / np.maximum(Lm[:-1], 6); tr = dl[max(0, i_a):min(len(dl), i_b)]
            check(f'{nm}: переход без чёрных кадров (мин. средняя яркость в окне ≥ 6/255)', Lm[max(0, i_a):i_b].min() >= 6, round(float(Lm[max(0, i_a):i_b].min()), 1))
            check(f'{nm}: рывок яркости между соседними кадрами (переход ≤ 15 %, ходьба ≤ 20 %: уход яркой лампы из кадра)', tr.max() <= .15 and dl[12:iend].max() <= .20, (round(float(tr.max()), 3), round(float(dl[12:iend].max()), 3)))
            print('   яркость кадров (каждый 5-й):', ' '.join(f'{v:.0f}' for v in Lm[::5]), '| пик скачка на кадре', int(np.argmax(dl)), flush=True)
            dd = np.array([np.abs(fr[i + 1].astype(np.int16) - fr[i].astype(np.int16)).mean() for i in range(NF - 1)])
            print(f'   |Δкадра| в переходе макс {dd[max(0, i_a):i_b].max():.1f}, медиана клипа {np.median(dd):.1f}; яркость фото-часть {Lm[:int(T0 * 30)].mean():.0f}, мир {Lm[int((T0 + T) * 30) + 5:].mean():.0f}', flush=True)
            check(f'{nm}: мир после перехода по яркости не «выпадает» (0,5…2× от фото-части)', .5 <= Lm[int((T0 + T) * 30) + 5:].mean() / max(1, Lm[:int(T0 * 30)].mean()) <= 2, round(float(Lm[int((T0 + T) * 30) + 5:].mean() / max(1, Lm[:int(T0 * 30)].mean())), 2))
            # ---- ходьба / столкновения / детерминизм ----
            wk = pg.evaluate("""()=>{const NC=window.NightCutTS,P=window.__P,W=P.p2w;const ph=NC.pathHits(P,.35);const pts=[];for(let t=0;t<=P.L;t+=.1){const c=NC.cam(P,t);pts.push([c.at[0],c.at[1],c.at[2]]);}
              const a=NC.cam(P,W.T0+W.T),b=NC.cam(P,P.L);let L=0;for(let i=1;i<pts.length;i++)L+=Math.hypot(pts[i][0]-pts[i-1][0],pts[i][2]-pts[i-1][2]);
              const c0=NC.cam(P,W.T0),dz0=Math.hypot(c0.at[0],c0.at[2]);
              NC.frame(P,9.0);const A=NC.canvas.getContext('2d').getImageData(0,0,720,1280).data.slice();NC.frame(P,4.2);NC.frame(P,9.0);const B=NC.canvas.getContext('2d').getImageData(0,0,720,1280).data;let df=0;for(let i=0;i<A.length;i++)if(A[i]!==B[i])df++;
              NC.frame(P,1.0);const A2=NC.canvas.getContext('2d').getImageData(0,0,720,1280).data.slice();NC.frame(P,2.0);NC.frame(P,1.0);const B2=NC.canvas.getContext('2d').getImageData(0,0,720,1280).data;let df2=0;for(let i=0;i<A2.length;i++)if(A2[i]!==B2[i])df2++;
              return {hits:ph.hits,n:ph.n,minD:ph.minD,dist:L,dzPost:Math.hypot(b.at[0]-a.at[0],b.at[2]-a.at[2]),startOff:dz0,diffWorld:df,diffLive:df2}}""")
            print('   ', wk, flush=True)
            check(f'{nm}: после перехода камера проходит ≥ 10 м', wk['dzPost'] >= 10, round(wk['dzPost'], 1))
            check(f'{nm}: без столкновений (радиус .35)', wk['hits'] == 0, (wk['hits'], round(wk['minD'], 2)))
            check(f'{nm}: нет временного шума (повторный рендер кадра побитово равен)', wk['diffWorld'] == 0 and wk['diffLive'] == 0, (wk['diffWorld'], wk['diffLive']))
            check(f'{nm}: сеть: только ORT и модель', not pg.ext and set(pg.hits) <= {'ort.wasm.min.js', 'ort-wasm-simd-threaded.mjs', 'ort-wasm-simd-threaded.wasm', 'model'} and not pg.errs, (pg.ext[:2], sorted(set(pg.hits)), pg.errs[:2]))
            # ---- образцы ----
            sel = [0, 40, 75, 85, 95, 120, 200, 300, 420]; sel = [i for i in sel if i < NF]
            sh = Image.new('RGB', (240 * len(sel), 426)); [sh.paste(Image.fromarray(fr[i]).resize((240, 426)), (j * 240, 0)) for j, i in enumerate(sel)]; sh.save(os.path.join(OUT, f'{nm}_sheet.jpg'), quality=88)
            tr_ = [int(T0 * 30) - 2 + j * 7 for j in range(6)]; tr_ = [i for i in tr_ if i < NF]; sh2 = Image.new('RGB', (240 * len(tr_), 426)); [sh2.paste(Image.fromarray(fr[i]).resize((240, 426)), (j * 240, 0)) for j, i in enumerate(tr_)]; sh2.save(os.path.join(OUT, f'{nm}_transition.jpg'), quality=88)
            if not NOMP4 and NF == 450:
                wp = os.path.join(TMP, nm + '.wav'); synth_wav(wp, info['kick'], info['snare']); mp = os.path.join(OUT, f'{nm}_p2w.mp4')
                subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-framerate', '30', '-i', os.path.join(fd, '%04d.jpg'), '-i', wp, '-c:v', 'libx264', '-crf', '18', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '160k', '-shortest', mp], check=True)
                s = json.loads(subprocess.run(['ffprobe', '-v', 'error', '-show_streams', '-of', 'json', mp], capture_output=True, text=True).stdout)['streams']; cs = {x['codec_type']: x['codec_name'] for x in s}
                check(f'{nm}: mp4 15 с h264+aac', cs.get('video') == 'h264' and cs.get('audio') == 'aac', cs)
            ctx.close()
        b.close()
    shutil.rmtree(TMP, ignore_errors=True)
    print(f'\n{sum(res)}/{len(res)} OK, {time.time() - t_all:.0f} с  образцы: {OUT}'); sys.exit(0 if all(res) else 1)
main()
