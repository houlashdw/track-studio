#!/usr/bin/env python3
"""Генерик-мир по фото (v58): app/lib/nc/photoworld.js (NC.pw) — глубина DAV2 -> метрика -> плоскости/остаток -> бесконечный проход, режим mode:'pw'.
python3 tools/test_geo.py [OUT=/home/claude/geo/out] [--photos a.jpg,b.jpg] [--quick] [--no-mp4]
По умолчанию: 2 фото пользователя (ТОЛЬКО локально, в репо/логи не кладутся) + /home/claude/geo/photos/*.jpg (кадры нашего движка, делает geo_common/mkphotos).
Проверки на фото: мир с позы фото vs фото (SSIM/рёбра/dE), проход >=12 м за 15 с, без столкновений, pitch<=8 град / roll<=1 град, вырожденных плоскостей/треугольников 0,
без чёрных/рваных кадров, время анализа (и CPU x4), сеть только ORT+модель, mp4 15 с h264+aac; для фото пользователя — сравнение с v55 (p2w)."""
import sys, os, io, json, math, base64, subprocess, time, shutil, glob, wave
import numpy as np, cv2
from PIL import Image
from playwright.sync_api import sync_playwright
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from geo_common import serve, newpage, EV, dec
ARGS = [a for a in sys.argv[1:] if not a.startswith('--')]
OUT = ARGS[0] if ARGS else '/home/claude/geo/out'; QUICK = '--quick' in sys.argv; NOMP4 = '--no-mp4' in sys.argv
USER = [p for p in ['/home/claude/livephoto/user_ref1.jpg', '/home/claude/ufb/ref2.jpg'] if os.path.exists(p)]
PH = USER + sorted(glob.glob('/home/claude/geo/photos/*.jpg'))
if '--photos' in sys.argv: PH = sys.argv[sys.argv.index('--photos') + 1].split(',')
os.makedirs(OUT, exist_ok=True); res = []
def check(n, ok, info=''):
    res.append(bool(ok)); print(('OK   ' if ok else 'FAIL ') + n + ('  ' + str(info) if info != '' else ''), flush=True)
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
    t_all = time.time(); TMP, srv, BASE = serve(); rows = []
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox', '--use-gl=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'])
        for ph in PH:
            nm = ('user_' if ph in USER else '') + os.path.splitext(os.path.basename(ph))[0]
            if ph in USER: nm = 'user%d' % (USER.index(ph) + 1)
            print(f'\n=== {nm} ===', flush=True)
            ctx, pg = newpage(b, BASE)
            u = 'data:image/jpeg;base64,' + base64.b64encode(open(ph, 'rb').read()).decode()
            info = pg.evaluate("""async(u)=>{const NC=window.NightCutTS;""" + EV + """const im=new Image();im.src=u;await im.decode();
              const lv=await NC.live.prepare(im,{});window.__lv=lv;window.__ev=ev;window.__im=im;
              const t0=performance.now();const W=NC.pw.build(lv,{});const ms=performance.now()-t0;
              const P=NC.plan({ev,seed:'geo_'+(u.length%997),counter:0,L:15,mode:'pw',live:lv,ref:null,cam:'fps',hand:'none'});window.__P=P;
              const Pw=NC.plan({ev,seed:'geo_'+(u.length%997),counter:0,L:15,mode:'pw',pmode:'world',live:lv,ref:null,cam:'fps',hand:'none'});window.__PW=Pw;
              return {depth:lv.info.src,depthMs:lv.info.ms,mode:P.mode,buildMs:Math.round(ms),info:W.info,T0:P.pw.T0,T:P.pw.T,L:P.L,kick:P.kick.map(x=>x[0]),snare:P.snare.map(x=>x[0])}}""", u)
            I = info['info']; print('   ', json.dumps({k: I[k] for k in ('calib', 'deltaDeg', 'thetaDeg', 'walls', 'ceil', 'Pz', 'degPlanes', 'degTris', 'resTris', 'analyzeMs')}, ensure_ascii=False), flush=True)
            check(f'{nm}: глубина DAV2 и режим pw', info['depth'] == 'model' and info['mode'] == 'pw', (info['depth'], info['mode']))
            check(f'{nm}: вырожденных плоскостей/треугольников 0', I['degPlanes'] == 0 and I['degTris'] == 0, (I['degPlanes'], I['degTris']))
            # время анализа с CPU x4
            cdp = ctx.new_cdp_session(pg); cdp.send('Emulation.setCPUThrottlingRate', {'rate': 4})
            t4 = pg.evaluate("()=>{const NC=window.NightCutTS,lv=window.__lv;const t=performance.now();NC.pw.build(lv,{});return performance.now()-t}"); cdp.send('Emulation.setCPUThrottlingRate', {'rate': 1})
            print(f'   анализ+сборка: {info["buildMs"]} мс, CPU x4: {t4:.0f} мс', flush=True)
            check(f'{nm}: сборка мира на CPU x4 <= 5 с', t4 <= 5000, round(t4))
            # первый кадр мира с позы фото против фото
            A = np.asarray(Image.open(ph).convert('RGB')); cr = cover(ph)
            d0 = pg.evaluate("()=>{const NC=window.NightCutTS,P=window.__PW;NC.frame(P,.4);return NC.canvas.toDataURL('image/png')}"); G = dec(d0)
            s0, e0, de0 = ssim(G, cr), edge_iou(G, cr), dE(G, cr)
            Image.fromarray(np.concatenate([cr, np.full((1280, 8, 3), 20, np.uint8), G], 1)).resize((728 // 2 + 4, 640)).save(os.path.join(OUT, f'{nm}_photo_vs_world.png'))
            print(f'   мир с позы фото: SSIM {s0:.2f}, рёбра {e0:.2f}, dE {de0:.1f}', flush=True)
            row = {'photo': nm, 'ssim': round(s0, 2), 'edge': round(e0, 2), 'dE': round(de0, 1), 'build': info['buildMs'], 'x4': round(t4), 'calib': I['calib'], 'walls': I['walls'], 'tris': I['resTris']}
            # v55 для фото пользователя
            if ph in USER:
                v55 = pg.evaluate("""()=>{const NC=window.NightCutTS,im=window.__im;const sc=NC.sceneFromImage(im,{});if(!sc.ok)return null;const fr=NC.sceneFrame(sc,{res:2,seed:'cmp'});return fr.cv.toDataURL('image/png')}""")
                if v55:
                    V = dec(v55); Ah = cv2.resize(A, (V.shape[1], V.shape[0]), interpolation=cv2.INTER_AREA); Gh = cv2.resize(G, (V.shape[1], V.shape[0]), interpolation=cv2.INTER_AREA); Ch = cv2.resize(cr, (V.shape[1], V.shape[0]), interpolation=cv2.INTER_AREA)
                    row['v55'] = {'edge': round(edge_iou(Ah, V), 2), 'dE': round(dE(Ah, V), 1)}; row['v58_same'] = {'edge': round(edge_iou(Ch, Gh), 2), 'dE': round(dE(Ch, Gh), 1)}
                    print('   v55 (эвристика):', row['v55'], ' v58 (тот же метод сравнения):', row['v58_same'], flush=True)
            # кадры клипа (гибрид)
            fd = os.path.join(TMP, 'fr_' + nm); os.makedirs(fd, exist_ok=True); t0 = time.time(); NF = 150 if QUICK else 450
            for k in range(0, NF, 30):
                arr = pg.evaluate("(k)=>{const NC=window.NightCutTS,o=[];for(let i=k;i<k+30;i++){NC.frame(window.__P,i/30);o.push(NC.canvas.toDataURL('image/jpeg',.92));}return o}", k)
                for j, d in enumerate(arr): open(os.path.join(fd, f'{k + j:04d}.jpg'), 'wb').write(base64.b64decode(d.split(',')[1]))
            print(f'   рендер {NF} кадров: {time.time() - t0:.0f} с', flush=True)
            fr = [np.asarray(Image.open(os.path.join(fd, f'{i:04d}.jpg')).convert('RGB')) for i in range(NF)]
            # резкость (v58.1): дисперсия лапласиана кадров прохода (6 и 10 с) против фото; плотность текселей пола/стен (пикселей экрана на тексель, 3 и 8 м)
            lap = lambda a_: float(cv2.Laplacian(cv2.cvtColor(a_, cv2.COLOR_RGB2GRAY).astype(np.float32), cv2.CV_32F, ksize=3).var())
            lp0 = lap(cr); lw = [lap(fr[i]) for i in (180, 300) if i < NF]; rsh = float(np.mean(lw)) / lp0 if lw else 1
            mg = pg.evaluate("()=>{const NC=window.NightCutTS,W=window.__P.pw.W,F=NC.pw.FOC;return W.planes.filter(p=>p.kind==='floor'||p.kind==='wall').map(p=>({k:p.kind,tsz:p.tsz,mb:(p.Wt*p.Ht*4*1.33+(p.det?p.det.W*p.det.H*4*1.33:0))/1e6,F}))}")
            mem = sum(m['mb'] for m in mg); fl = [m for m in mg if m['k'] == 'floor']; magv = (3.0 / fl[0]['F'] and fl[0]['tsz'] / (3.0 / fl[0]['F'])) if fl else 0
            row_sharp = {'lap_photo': round(lp0), 'lap_walk': round(float(np.mean(lw))), 'ratio': round(rsh, 2), 'floor_px_per_texel_3m': round(magv, 1), 'tex_MB_floor_walls': round(mem, 1)}
            print('    резкость:', row_sharp, flush=True)
            check(f'{nm}: резкость прохода (лаплас 6/10 с) >= 0.25 от фото', rsh >= .25, round(rsh, 2))
            check(f'{nm}: пол <= 6 px экрана на тексель на 3 м', magv <= 6, round(magv, 1))
            check(f'{nm}: текстуры пола/стен <= 64 МБ', mem <= 64, round(mem, 1))
            row['sharp'] = row_sharp
            Lm = np.array([cv2.cvtColor(cv2.resize(f, (90, 160), interpolation=cv2.INTER_AREA), cv2.COLOR_RGB2GRAY).mean() for f in fr])
            iend = min(NF - 1, int((info['L'] - 1.0) * 30)); i0 = int(info['T0'] * 30) - 3
            dl = np.abs(np.diff(Lm)) / np.maximum(Lm[:-1], 6); dd = np.array([np.abs(fr[i + 1].astype(np.int16) - fr[i].astype(np.int16)).mean() for i in range(NF - 1)])
            check(f'{nm}: без чёрных кадров (мин. яркость на 12..{iend} >= 6)', Lm[12:iend].min() >= 6, round(float(Lm[12:iend].min()), 1))
            check(f'{nm}: без рваных кадров (скачок яркости <= 25 %, |dкадра| <= 30)', dl[12:iend].max() <= .25 and dd[12:iend].max() <= 30, (round(float(dl[12:iend].max()), 3), round(float(dd[12:iend].max()), 1)))
            wk = pg.evaluate("""()=>{const NC=window.NightCutTS,P=window.__P,Pw=P.pw;const h=NC.pathHits(P,.35);let pm=0,rm=0,z0=null,z1=0;for(let t=Pw.T0+Pw.T;t<=P.L;t+=.05){const c=NC.cam(P,t);pm=Math.max(pm,Math.abs(c.pitch));rm=Math.max(rm,Math.abs(c.roll));if(z0===null)z0=c.z;z1=c.z;}
              NC.frame(P,9);const A=NC.canvas.getContext('2d').getImageData(0,0,720,1280).data.slice();NC.frame(P,4.2);NC.frame(P,9);const B=NC.canvas.getContext('2d').getImageData(0,0,720,1280).data;let df=0;for(let i=0;i<A.length;i++)if(A[i]!==B[i])df++;
              return {hits:h.hits,minD:h.minD,pitch:pm*57.3,roll:rm*57.3,dist:z1-z0,diff:df}}""")
            print('   ', {k: (round(v, 2) if isinstance(v, float) else v) for k, v in wk.items()}, flush=True)
            check(f'{nm}: проход >= 12 м за 15 с', wk['dist'] >= 12 - (0 if info['T0'] == 0 else 1.5), round(wk['dist'], 1))
            check(f'{nm}: без столкновений (r .35)', wk['hits'] == 0, (wk['hits'], round(wk['minD'], 2)))
            check(f'{nm}: pitch <= 8 град, roll <= 1 град', wk['pitch'] <= 8 and wk['roll'] <= 1, (round(wk['pitch'], 1), round(wk['roll'], 2)))
            check(f'{nm}: без временного шума', wk['diff'] == 0, wk['diff'])
            check(f'{nm}: сеть только ORT и модель', not pg.ext and set(pg.hits) <= {'ort.wasm.min.js', 'ort-wasm-simd-threaded.mjs', 'ort-wasm-simd-threaded.wasm', 'model'} and not pg.errs, (pg.ext[:2], pg.errs[:2]))
            row.update(dist=round(wk['dist'], 1), pitch=round(wk['pitch'], 1), roll=round(wk['roll'], 2), hits=wk['hits'], minL=round(float(Lm[12:iend].min()), 1)); rows.append(row)
            sel = [i for i in [0, 40, 75, 90, 120, 200, 300, 420] if i < NF]
            sh = Image.new('RGB', (240 * (len(sel) + 1), 426)); sh.paste(Image.fromarray(cr).resize((240, 426)), (0, 0)); [sh.paste(Image.fromarray(fr[i]).resize((240, 426)), ((j + 1) * 240, 0)) for j, i in enumerate(sel)]; sh.save(os.path.join(OUT, f'{nm}_sheet.jpg'), quality=88)
            if not NOMP4 and NF == 450:
                wp = os.path.join(TMP, nm + '.wav'); synth_wav(wp, info['kick'], info['snare']); mp = os.path.join(OUT, f'{nm}_pw.mp4')
                subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-framerate', '30', '-i', os.path.join(fd, '%04d.jpg'), '-i', wp, '-c:v', 'libx264', '-crf', '18', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '160k', '-shortest', mp], check=True)
                s = json.loads(subprocess.run(['ffprobe', '-v', 'error', '-show_streams', '-of', 'json', mp], capture_output=True, text=True).stdout)['streams']; cs = {x['codec_type']: x['codec_name'] for x in s}
                check(f'{nm}: mp4 15 с h264+aac', cs.get('video') == 'h264' and cs.get('audio') == 'aac', cs)
            shutil.rmtree(fd, ignore_errors=True); ctx.close()
        b.close()
    json.dump(rows, open(os.path.join(OUT, 'geo_report.json'), 'w'), ensure_ascii=False, indent=1)
    print(f'\n{sum(res)}/{len(res)} OK, {time.time() - t_all:.0f} с  образцы: {OUT}'); sys.exit(0 if all(res) else 1)
main()
