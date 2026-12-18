#!/usr/bin/env python3
"""«Сцена по фото» (v53): NC.sceneFromImage -> граф сцены -> локация 'photo' (app/lib/nc/nightcut.js).
python3 tools/test_scenegen.py [OUT=/home/claude/scenegen/out] [--user ФОТО.jpg] [--quick] [--no-mp4]
Фото пользователя — ТОЛЬКО локально (в репо/логи не кладётся), по умолчанию /home/claude/livephoto/user_ref1.jpg; нет файла — тест идёт без него.
Картинки: кадры нашего движка (улица, лес, причал, рельсы, поле) + PIL-тоннель/метро + фото пользователя. Метрики на кадр: классы плоскостей (разумны ли),
 схожесть «фото | кадр сцены с той же точки»: IoU масок плоскостей (повторный разбор кадра тем же анализатором), IoU рёбер (Sobel, расширение), ΔE палитры (k-means Lab),
 расстояние точек схода (доля диагонали), ряды ламп. Плюс: без ref кадры = git HEAD побитово, проход без столкновений, статичный кадр без шума, время разбора при CPU x4."""
import sys, os, io, json, math, base64, subprocess, threading, http.server, functools, time, shutil, tempfile
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFilter
from playwright.sync_api import sync_playwright
ARGS = [a for a in sys.argv[1:] if not a.startswith('--')]
OUT = ARGS[0] if ARGS else '/home/claude/scenegen/out'; QUICK = '--quick' in sys.argv; NOMP4 = '--no-mp4' in sys.argv
USER = '/home/claude/livephoto/user_ref1.jpg'
if '--user' in sys.argv: USER = sys.argv[sys.argv.index('--user') + 1]
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); NCDIR = os.path.join(REPO, 'app', 'lib', 'nc')
os.makedirs(OUT, exist_ok=True); res = []
def check(n, ok, info=''):
    res.append(bool(ok)); print(('OK   ' if ok else 'FAIL ') + n + ('  ' + str(info) if info != '' else ''), flush=True)
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a, **k): pass
def serve(root):
    s = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=root)); threading.Thread(target=s.serve_forever, daemon=True).start(); return s
TMP = tempfile.mkdtemp(prefix='sg_', dir='/home/claude')
os.symlink(NCDIR, os.path.join(TMP, 'nc')); os.makedirs(os.path.join(TMP, 'nc_old'))
old = subprocess.run(['git', 'show', 'HEAD:app/lib/nc/nightcut.js'], cwd=REPO, capture_output=True, text=True).stdout
open(os.path.join(TMP, 'nc_old', 'nightcut.js'), 'w', encoding='utf-8').write(old)
open(os.path.join(TMP, 'new.html'), 'w').write('<!doctype html><meta charset=utf-8><body><script src="nc/nightcut.js"></script><script>var NC=window.NightCutTS</script>')
open(os.path.join(TMP, 'old.html'), 'w').write('<!doctype html><meta charset=utf-8><body><script src="nc_old/nightcut.js"></script><script>var NC=window.NightCutTS</script>')
srv = serve(TMP); BASE = f'http://127.0.0.1:{srv.server_port}/'
b64u = lambda p: 'data:image/jpeg;base64,' + base64.b64encode(open(p, 'rb').read()).decode()
def dec(d): return np.asarray(Image.open(io.BytesIO(base64.b64decode(d.split(',')[1]))).convert('RGB'))

def tunnel(path):  # метро/тоннель: коробка в перспективе, ряд ламп на потолке, плитка, шпалы-плитка пола
    W, H = 360, 640; im = Image.new('RGB', (W, H), (20, 22, 26)); d = ImageDraw.Draw(im); vx, vy = W * .5, H * .46
    tl, tr, bl, br = (W * .08, H * .12), (W * .92, H * .12), (W * .0, H * .98), (W * 1.0, H * .98)
    d.polygon([tl, tr, (vx + 8, vy - 8), (vx - 8, vy - 8)], fill=(70, 72, 76)); d.polygon([bl, br, (vx + 8, vy + 8), (vx - 8, vy + 8)], fill=(58, 56, 52))
    d.polygon([tl, (vx - 8, vy - 8), (vx - 8, vy + 8), bl], fill=(120, 126, 118)); d.polygon([tr, (vx + 8, vy - 8), (vx + 8, vy + 8), br], fill=(112, 118, 112))
    for k in range(1, 14):  # плитка/швы и лампы с геометрическим шагом
        t = 1 - .78 ** k; x1 = tl[0] + (vx - tl[0]) * t; y1 = tl[1] + (vy - tl[1]) * t; x2 = tr[0] + (vx - tr[0]) * t; y2 = y1
        d.line([(x1, y1), (x1, bl[1] + (vy - bl[1]) * t)], fill=(90, 96, 90), width=1); d.line([(x2, y1), (x2, bl[1] + (vy - bl[1]) * t)], fill=(90, 96, 90), width=1)
        r = max(1, int(7 * (1 - t) ** 1.5 + 1)); cx = vx; cy = tl[1] + (vy - tl[1]) * t + 4
        d.ellipse([cx - r * 2, cy - r, cx + r * 2, cy + r], fill=(255, 246, 210))
    im.filter(ImageFilter.GaussianBlur(.7)).save(path, quality=92)

EV = "const ev={dur:40,bpm:120,seed:7,kick:[],snare:[],hat:[],b808:[],fx:[],lead:[],sections:[{name:'verse',t0:0,t1:20},{name:'hook',t0:20,t1:40}],palette:{profile:'experimental'}};for(let i=0;i<60;i++){ev.kick.push([i*.5,1]);if(i%2)ev.snare.push([i*.5,.9]);ev.hat.push([i*.25,.5]);}"
# ---- метрики (Python) ----
def sectors(vp, ang, w, h):
    yy, xx = np.mgrid[0:h, 0:w]; a = np.degrees(np.arctan2(yy - vp[1], xx - vp[0])); m = np.full((h, w), 3, np.int8)
    m[(a >= ang['FR']) & (a < ang['FL'])] = 0; m[(a >= ang['CR']) & (a < ang['FR'])] = 1; m[(a < ang['CR']) & (a >= ang['CL'])] = 2; return m
def iou_planes(m1, m2): return [float(((m1 == k) & (m2 == k)).sum() / max(1, ((m1 == k) | (m2 == k)).sum())) for k in range(4)]
def edges(a, w=144):
    g = cv2.cvtColor(cv2.resize(a, (w, int(a.shape[0] * w / a.shape[1])), interpolation=cv2.INTER_AREA), cv2.COLOR_RGB2GRAY).astype(np.float32); g = cv2.GaussianBlur(g, (0, 0), 1.0)
    gx = cv2.Sobel(g, cv2.CV_32F, 1, 0); gy = cv2.Sobel(g, cv2.CV_32F, 0, 1); mg = np.hypot(gx, gy); return mg > np.percentile(mg, 88)
def edge_iou(a, b):
    ea, eb = edges(a), edges(b); hh = min(ea.shape[0], eb.shape[0]); ea, eb = ea[:hh], eb[:hh]; k = np.ones((5, 5), np.uint8); da, db = cv2.dilate(ea.astype(np.uint8), k) > 0, cv2.dilate(eb.astype(np.uint8), k) > 0
    return float(((ea & db).sum() + (eb & da).sum()) / max(1, ea.sum() + eb.sum()))  # доля рёбер, у которых в пределах 2 px есть ребро другого (двусторонне)
def pal(a, k=5):
    s = cv2.resize(a, (48, 85), interpolation=cv2.INTER_AREA).reshape(-1, 3).astype(np.float32); lab = cv2.cvtColor(s.reshape(-1, 1, 3).astype(np.uint8), cv2.COLOR_RGB2LAB).reshape(-1, 3).astype(np.float32)
    cr = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 1.0); _, lb, c = cv2.kmeans(lab, k, None, cr, 3, cv2.KMEANS_PP_CENTERS); wgt = np.bincount(lb.ravel(), minlength=k) / len(lb); return c, wgt
def dE(a, b):
    ca, wa = pal(a); cb, wb = pal(b); tot = 0
    for c, w in zip(ca, wa): tot += w * np.min(np.linalg.norm(cb - c, axis=1))
    for c, w in zip(cb, wb): tot += w * np.min(np.linalg.norm(ca - c, axis=1))
    return float(tot / 2)
def meanL(a): return float(cv2.cvtColor(cv2.resize(a, (32, 56)), cv2.COLOR_RGB2LAB)[..., 0].mean() * 100 / 255)

def main():
    t_all = time.time()
    imgs = {}  # имя -> (путь, ожидание классов)
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox', '--use-gl=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'])
        def newpage(new=True):
            ctx = b.new_context(viewport={'width': 800, 'height': 600}); pg = ctx.new_page(); pg.errs = []; pg.ext = []
            pg.on('pageerror', lambda e: pg.errs.append(str(e)[:200])); pg.on('console', lambda m: (pg.errs.append(m.text[:200]) if m.type == 'error' else None))
            ctx.route(lambda u: not u.startswith('http://127.0.0.1') and not u.startswith('data:') and not u.startswith('blob:'), lambda r: (pg.ext.append(r.request.url), r.abort()))
            pg.goto(BASE + ('new.html' if new else 'old.html')); pg.wait_for_function('!!window.NightCutTS', timeout=30000); return pg, ctx
        pg, ctx = newpage()
        # ---- набор картинок ----
        for nm, loc, kw in [('street', 'street', {'x': 0, 'z': 3}), ('forest', 'forest', {'x': 0, 'z': 3}), ('dock', 'dock', {'x': 0, 'z': 3}), ('rails', 'rails', {'x': 0, 'z': 3}), ('field', 'field', {'x': 0, 'z': 3})]:
            d = pg.evaluate("([n,kw])=>{" + EV + "const r=NC.locFrame(n,Object.assign({w:360,h:640,seed:'tg_'+n,t:2.5},kw));return r.cv.toDataURL('image/png')}", [loc, kw])
            pth = os.path.join(OUT, f'src_{nm}.png'); open(pth, 'wb').write(base64.b64decode(d.split(',')[1])); imgs[nm] = pth
        tunnel(os.path.join(OUT, 'src_tunnel.png')); imgs['tunnel'] = os.path.join(OUT, 'src_tunnel.png')
        has_user = os.path.exists(USER)
        if has_user: imgs['user'] = USER
        if QUICK: imgs = {k: v for k, v in imgs.items() if k in ('user', 'street', 'tunnel')}
        EXP = {'street': {'floor': ['asph', 'conc', 'tile', 'dirt', 'grass'], 'any': True}, 'tunnel': {'top': ['ceiling'], 'any': True}, 'user': {'top': ['ceiling'], 'right': ['storefront', 'houses', 'wall'], 'floor': ['conc', 'asph', 'tile']}}
        rows = {}
        for nm, pth in imgs.items():
            dur = 'data:image/' + ('png' if pth.endswith('png') else 'jpeg') + ';base64,' + base64.b64encode(open(pth, 'rb').read()).decode()
            r = pg.evaluate("""async(u)=>{const im=new Image();im.src=u;await im.decode();const NC=window.NightCutTS;const t0=performance.now();const S=NC.sceneFromImage(im,{});const t1=performance.now();
              let png=null,cal=null,ms2=0,S2=null,f2=null;if(S.ok){const t2=performance.now();NC.sceneCalibrate(S);ms2=performance.now()-t2;const fr=NC.sceneFrame(S,{res:2,seed:'a'});png=fr.cv.toDataURL('image/png');
              const im2=new Image();im2.src=png;await im2.decode();S2=NC.sceneFromImage(im2,{});}
              const sm=(s)=>s?{ok:s.ok,conf:s.conf,vp:s.vp,w:s.w,h:s.h,ang:s.ang,floor:s.floor.cls,top:s.top.cls,left:s.left.cls,right:s.right.cls,lamps:s.lamps.length,lampRows:s.lampRows,pitch:s.lampPitch?s.lampPitch.p:null,desc:s.desc,ms:s.ms,layout:s.layout}:null;
              return {S:sm(S),S2:sm(S2),png,ms:t1-t0,calMs:ms2}}""", dur)
            rows[nm] = r; S = r['S']
            print(f"  [{nm}] ok={S['ok']} conf={S['conf']} {S['desc']}  ({r['ms']:.0f} мс)")
            check(f'{nm}: сцена разобрана или честный откат на 8 локаций (conf низкая)', S['ok'] or S['conf'] < .35, (S['ok'], S['conf']))
            if nm in EXP:
                e = EXP[nm]; okc = all(S[k] in v for k, v in e.items() if k != 'any'); check(f'{nm}: классы плоскостей разумны', okc, {k: S[k] for k in ('floor', 'top', 'left', 'right')})
            if r['png']:
                A = np.asarray(Image.open(pth).convert('RGB')); G = dec(r['png']); S2 = r['S2']
                Ah = cv2.resize(A, (G.shape[1], G.shape[0]), interpolation=cv2.INTER_AREA); side = np.concatenate([Ah, np.full((G.shape[0], 8, 3), 20, np.uint8), G], 1)
                Image.fromarray(side).save(os.path.join(OUT, f'cmp_{nm}.png'))
                # маски плоскостей: фото по его графу, кадр — по графу, разобранному тем же анализатором
                w, h = S['w'], S['h']; m1 = sectors((S['vp']['x'], S['vp']['y']), S['ang'], w, h)
                if S2 and S2['ok']:
                    m2 = sectors((S2['vp']['x'] * w / S2['w'], S2['vp']['y'] * h / S2['h']), S2['ang'], w, h); ious = iou_planes(m1, m2); vpd = math.hypot(S['vp']['x'] - S2['vp']['x'] * w / S2['w'], S['vp']['y'] - S2['vp']['y'] * h / S2['h']) / math.hypot(w, h)
                else: m2 = None; ious = [0, 0, 0, 0]; vpd = 1
                ei = edge_iou(A, G); de = dE(A, G); dl = meanL(G) - meanL(A)
                rows[nm]['m'] = {'iou': [round(x, 2) for x in ious], 'iou_mean': round(float(np.mean(ious)), 2), 'edge': round(ei, 2), 'dE': round(de, 1), 'vp_d': round(vpd, 3), 'dL': round(dl, 1),
                                 'lamps': [S['lamps'], S2['lamps'] if S2 else None], 'rows': [S['lampRows'], S2['lampRows'] if S2 else None]}
                print('     ', rows[nm]['m'])
                check(f'{nm}: точка схода кадра рядом с фото (<12% диагонали)', vpd < .12, round(vpd, 3))
                check(f'{nm}: ΔE палитры ≤ 30, яркость ±20', de <= 30 and abs(dl) <= 20, (round(de, 1), round(dl, 1)))
                check(f'{nm}: IoU плоскостей (среднее) ≥ .35', np.mean(ious) >= .35, rows[nm]['m']['iou'])
        # ---- статика / детерминизм ----
        pg2 = pg; nm0 = 'user' if 'user' in imgs else 'tunnel'; pth0 = imgs[nm0]
        dur = 'data:image/' + ('png' if pth0.endswith('png') else 'jpeg') + ';base64,' + base64.b64encode(open(pth0, 'rb').read()).decode()
        r = pg2.evaluate("""async(u)=>{const im=new Image();im.src=u;await im.decode();const NC=window.NightCutTS;const S=NC.sceneFromImage(im,{});NC.sceneCalibrate(S);
          const a=NC.sceneFrame(S,{res:2,seed:'a',t:2}).cv.toDataURL('image/png'),b2=NC.sceneFrame(S,{res:2,seed:'a',t:2}).cv.toDataURL('image/png');
          const ev=null;return {a,b2,same:a===b2}}""", dur)
        A1, A2 = dec(r['a']).astype(np.float32), dec(r['b2']).astype(np.float32); check('статичный кадр: два рендера различаются < 0.6 (нет временного шума)', np.abs(A1 - A2).mean() < .6, round(float(np.abs(A1 - A2).mean()), 3))
        # ---- проход: столкновения, длины, лента кадров ----
        sheet_paths = {}
        for nm in [k for k in ('user', 'tunnel', 'street') if k in imgs]:
            pth = imgs[nm]; dur = 'data:image/' + ('png' if pth.endswith('png') else 'jpeg') + ';base64,' + base64.b64encode(open(pth, 'rb').read()).decode()
            r = pg.evaluate("""async([u,evs])=>{const im=new Image();im.src=u;await im.decode();const NC=window.NightCutTS;const S=NC.sceneFromImage(im,{});NC.sceneCalibrate(S);""" + EV + """
              const out={};for(const L of [15,30,60]){const P=NC.plan({ev,seed:'w'+L,counter:0,L,mode:'atmo',style:'low',edit:'long',ov:false,ref:Object.assign({},S.ref,{scene:S})});const ph=NC.pathHits(P,.35);out['L'+L]={place:P.atmo.name||P.atmo.loc||null,hits:ph.hits,n:ph.n,minD:ph.minD,cuts:P.atmo.shots.length};}
              const P=NC.plan({ev,seed:'w15',counter:0,L:15,mode:'atmo',style:'low',edit:'long',ov:false,ref:Object.assign({},S.ref,{scene:S})});P.atmo.ww=360;P.atmo.hh=640;const fr=[];for(let i=0;i<8;i++){NC.frame(P,i*1.9+.3);fr.push(P.atmo.cv.toDataURL('image/jpeg',.85));}
              return {out,fr,info:(NC.info?NC.info(P):null)}}""", [dur, 0])
            for L, v in r['out'].items(): check(f'{nm}: проход {L} без столкновений, один план', v['hits'] == 0 and v['cuts'] == 1, v)
            ims = [Image.open(io.BytesIO(base64.b64decode(d.split(',')[1]))).convert('RGB').resize((180, 320)) for d in r['fr']]
            sheet = Image.new('RGB', (180 * 8, 320)); [sheet.paste(im_, (i * 180, 0)) for i, im_ in enumerate(ims)]; sp = os.path.join(OUT, f'walk_{nm}.png'); sheet.save(sp); sheet_paths[nm] = sp
        # ---- без ref = HEAD побитово ----
        def hashes(new):
            q, c2 = newpage(new)
            h = q.evaluate("""()=>{""" + EV + """const out={};for(const pl of ['street','forest','dock','rails','field','grave']){const P=NC.plan({ev,seed:'bit_'+pl,counter:0,L:15,mode:'atmo',style:'low',edit:'long',ov:false,place:pl});
              const hs=[];for(const t of [1.2,6.5]){NC.frame(P,t);const cv=P.atmo.cv,d=cv.getContext('2d').getImageData(0,0,cv.width,cv.height).data;let x=2166136261;for(let i=0;i<d.length;i+=3){x^=d[i];x=Math.imul(x,16777619)>>>0;}hs.push(x);}out[pl]=hs;}
              const P0=NC.plan({ev,seed:'bit_auto',counter:0,L:15,mode:'atmo',style:'low',edit:'long',ov:false});out.auto=[P0.atmo.name||P0.atmo.loc||''];return out}""".replace('window.NightCutTS', 'NightCutTS').replace('const out', 'const NC=window.NightCutTS;const out', 1)); c2.close(); return h
        hn, ho = hashes(True), hashes(False); check('без ref кадры = git HEAD побитово (6 локаций × 2 кадра)', hn == ho, {k: (hn[k] == ho[k]) for k in hn})
        # ---- время разбора на CPU x4 ----
        cdp = ctx.new_cdp_session(pg); cdp.send('Emulation.setCPUThrottlingRate', {'rate': 4}); worst = 0
        for nm, pth in imgs.items():
            dur = 'data:image/' + ('png' if pth.endswith('png') else 'jpeg') + ';base64,' + base64.b64encode(open(pth, 'rb').read()).decode()
            tt = pg.evaluate("""async(u)=>{const im=new Image();im.src=u;await im.decode();const NC=window.NightCutTS;const t0=performance.now();const S=NC.sceneFromImage(im,{});if(S.ok)NC.sceneCalibrate(S);return performance.now()-t0}""", dur); worst = max(worst, tt)
        cdp.send('Emulation.setCPUThrottlingRate', {'rate': 1}); check('разбор + калибровка на CPU x4 ≤ 6 с (макс по картинкам)', worst <= 6000, f'{worst:.0f} мс')
        check('сеть: внешних запросов 0, ошибок страницы 0', not pg.ext and not pg.errs, (pg.ext[:2], pg.errs[:2]))
        # ---- mp4 (h264+aac) ----
        if not NOMP4:
            sr = 44100; n = sr * 15; y = np.zeros(n, np.float32)
            for i in range(30):
                t0 = int(i * .5 * sr); L = min(int(.25 * sr), n - t0); tt = np.arange(L) / sr; y[t0:t0 + L] += (np.sin(2 * np.pi * (50 + 90 * np.exp(-tt * 25)) * tt) * np.exp(-tt * 9)).astype(np.float32) * .6
            import wave
            wv = wave.open(os.path.join(TMP, 'a.wav'), 'wb'); wv.setnchannels(1); wv.setsampwidth(2); wv.setframerate(sr); wv.writeframes((np.clip(y, -1, 1) * 32000).astype(np.int16).tobytes()); wv.close()
            for nm in [k for k in ('user', 'tunnel', 'street') if k in imgs]:
                pth = imgs[nm]; dur = 'data:image/' + ('png' if pth.endswith('png') else 'jpeg') + ';base64,' + base64.b64encode(open(pth, 'rb').read()).decode(); fd = os.path.join(TMP, 'fr_' + nm); os.makedirs(fd, exist_ok=True)
                pg.evaluate("""async([u])=>{const im=new Image();im.src=u;await im.decode();const NC=window.NightCutTS;const S=NC.sceneFromImage(im,{});NC.sceneCalibrate(S);""" + EV + """
                  window.__P=NC.plan({ev,seed:'mp4',counter:0,L:15,mode:'atmo',style:'low',edit:'long',ov:false,ref:Object.assign({},S.ref,{scene:S})});window.__P.atmo.ww=360;window.__P.atmo.hh=640;}""", [dur])
                t0 = time.time()
                for k in range(0, 450, 30):
                    arr = pg.evaluate("(k)=>{const NC=window.NightCutTS,o=[];for(let i=k;i<k+30;i++){NC.frame(window.__P,i/30);o.push(window.__P.atmo.cv.toDataURL('image/jpeg',.92));}return o}", k)
                    for j, d in enumerate(arr): open(os.path.join(fd, f'{k + j:04d}.jpg'), 'wb').write(base64.b64decode(d.split(',')[1]))
                mp = os.path.join(OUT, f'walk_{nm}.mp4')
                subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-framerate', '30', '-i', os.path.join(fd, '%04d.jpg'), '-i', os.path.join(TMP, 'a.wav'), '-vf', 'scale=720:1280:flags=lanczos,format=yuv420p', '-c:v', 'libx264', '-crf', '18', '-c:a', 'aac', '-b:a', '160k', '-shortest', mp], check=True)
                pr = json.loads(subprocess.run(['ffprobe', '-v', 'error', '-show_streams', '-of', 'json', mp], capture_output=True, text=True).stdout)['streams']; cs = {s['codec_type']: s['codec_name'] for s in pr}
                check(f'{nm}: mp4 15 с h264+aac', cs.get('video') == 'h264' and cs.get('audio') == 'aac', (cs, f'{time.time() - t0:.0f} с'))
        b.close()
    json.dump({k: {'S': v['S'], 'm': v.get('m'), 'ms': v['ms']} for k, v in rows.items()}, open(os.path.join(OUT, 'metrics.json'), 'w'), ensure_ascii=False, indent=1)
    shutil.rmtree(TMP, ignore_errors=True)
    print(f'\n{sum(res)}/{len(res)} OK, {time.time() - t_all:.0f} с'); sys.exit(0 if all(res) else 1)
main()
