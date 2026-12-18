#!/usr/bin/env python3
"""Камера «игрок от первого лица» (v54): app/lib/nc/nightcut.js, режим «Атмосфера», cam:'fps' (cam:'smooth' = прежняя).
python3 tools/test_fps.py [OUT=/home/claude/fps/out] [--user ФОТО.jpg] [--quick] [--no-mp4]
Фото пользователя — только локально (по умолчанию /home/claude/livephoto/user_ref1.jpg), в репо/логи не кладётся.
Проверки: высота глаз 1,60–1,70, боб 2–4 см с периодом шага, шаги на сетке бита (по узлам и независимо по кикам), скорость 1,2–1,6 (хук быстрее), стопы без хука,
ограничение ускорения, саккады (150–300 мс, пик скорости, удержание 0,6–2 с, возврат), отсутствие дрожи, FOV 90°, 16:9, без столкновений (8 локаций + фото × 15/30/60 с),
вьюмодель видна справа снизу на всех кадрах (рука вкл), фонарик светит конусом, «Плавно» = git HEAD побитово, детерминизм. Образцы mp4+лист кадров."""
import sys, os, io, json, math, base64, subprocess, threading, http.server, functools, time, shutil, tempfile, wave
import numpy as np
from PIL import Image
from playwright.sync_api import sync_playwright
ARGS = [a for a in sys.argv[1:] if not a.startswith('--')]
OUT = ARGS[0] if ARGS else '/home/claude/fps/out'; QUICK = '--quick' in sys.argv; NOMP4 = '--no-mp4' in sys.argv
USER = '/home/claude/livephoto/user_ref1.jpg'
if '--user' in sys.argv: USER = sys.argv[sys.argv.index('--user') + 1]
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); NCDIR = os.path.join(REPO, 'app', 'lib', 'nc')
os.makedirs(OUT, exist_ok=True); res = []
def check(n, ok, info=''):
    res.append(bool(ok)); print(('OK   ' if ok else 'FAIL ') + n + ('  ' + str(info) if info != '' else ''), flush=True)
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a, **k): pass
TMP = tempfile.mkdtemp(prefix='fps_', dir='/home/claude/fps')
os.symlink(NCDIR, os.path.join(TMP, 'nc')); os.makedirs(os.path.join(TMP, 'nc_old'))
old = subprocess.run(['git', 'show', 'HEAD:app/lib/nc/nightcut.js'], cwd=REPO, capture_output=True, text=True).stdout
open(os.path.join(TMP, 'nc_old', 'nightcut.js'), 'w', encoding='utf-8').write(old)
for nm, d in (('new', 'nc'), ('old', 'nc_old')): open(os.path.join(TMP, nm + '.html'), 'w').write(f'<!doctype html><meta charset=utf-8><body><script src="{d}/nightcut.js"></script>')
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=TMP)); threading.Thread(target=srv.serve_forever, daemon=True).start(); BASE = f'http://127.0.0.1:{srv.server_port}/'
# событие-заглушка: 120 bpm, кик на каждой доле, снейр на 2 и 4, хук с 20-й секунды (окно клипа ~ 4-я секунда)
EV = "const ev={dur:60,bpm:120,seed:7,kick:[],snare:[],hat:[],b808:[],fx:[],lead:[],sections:[{name:'verse',t0:0,t1:20},{name:'hook',t0:20,t1:60}],palette:{profile:'experimental'}};for(let i=0;i<120;i++){ev.kick.push([i*.5,1]);if(i%2)ev.snare.push([i*.5,.9]);ev.hat.push([i*.25,.5]);if(i%4===0)ev.b808.push([i*.5,.6,40,.9]);}"
LOCS = ['street', 'yard', 'field', 'rails', 'grave', 'forest', 'dock']
def dec(d): return np.asarray(Image.open(io.BytesIO(base64.b64decode(d.split(',')[1]))).convert('RGB'))
SAMPLE = """(o)=>{const NC=window.NightCutTS;""" + EV + """
 const P=NC.plan(Object.assign({ev,seed:'f'+o.seed,counter:0,L:o.L,mode:'atmo',style:'low',edit:'long',ov:false,cam:'fps',hand:'torch'},o.plan||{}));
 const f=NC.fps(P);const hz=240,n=Math.floor(P.L*hz),o2={y:[],v:[],phi:[],head:[],gy:[],gp:[],roll:[],x:[],z:[],yaw:[],pitch:[]};
 for(let i=0;i<n;i++){const t=i/hz,p=f.pose(t),h=p.st.h;o2.y.push(h.y);o2.v.push(h.v);o2.phi.push(h.phi);o2.head.push(h.head);o2.gy.push(p.st.gy);o2.gp.push(p.st.gp);o2.roll.push(p.st.roll);o2.x.push(p.at[0]);o2.z.push(p.at[2]);o2.yaw.push(p.st.yaw);o2.pitch.push(p.st.pitch);}
 return {s:o2,eye:P.info.eye,fov:P.info.fov,L:P.L,hookT:P.hookT,place:P.info.place,hz,nodes:f.F.nodes.map(q=>[q.t,q.I,q.hook?1:0,q.bridge?1:0]),stops:f.F.stops,kick:P.kick.map(q=>q[0]),g:f.F.g,ph0:f.F.ph0,beat:f.F.beat,vnom:f.F.vnom,
  gaze:f.gaze.map(e=>({t0:e.t0,din:e.din,hold:e.hold,dout:e.dout,kind:e.kind})),ww:P.atmo.ww,hh:P.atmo.hh}}"""
def main():
    t_all = time.time(); sheets = {}
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox', '--use-gl=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'])
        def newpage(new=True):
            ctx = b.new_context(viewport={'width': 800, 'height': 600}); pg = ctx.new_page(); pg.errs = []; pg.ext = []
            pg.on('pageerror', lambda e: pg.errs.append(str(e)[:200])); pg.on('console', lambda m: (pg.errs.append(m.text[:200]) if m.type == 'error' and 'favicon' not in m.text and '404' not in m.text else None))
            ctx.route(lambda u: not u.startswith('http://127.0.0.1') and not u.startswith('data:') and not u.startswith('blob:'), lambda r: (pg.ext.append(r.request.url), r.abort()))
            pg.goto(BASE + ('new.html' if new else 'old.html')); pg.wait_for_function('!!window.NightCutTS', timeout=30000); return pg, ctx
        pg, ctx = newpage()
        # ---------------- кинематика (street/field/photo-free; 15 с, 3 сида) ----------------
        seeds = [1, 2] if QUICK else [1, 2, 3, 4]
        agg = {'eye': [], 'p2p': [], 'bobT': [], 'grid': [], 'kick': [], 'vnorm': [], 'vhook': [], 'vhookmin': [], 'acc': [], 'stops': [], 'stopv': [], 'fov': [], 'jit': [], 'sacc': [], 'hold': [], 'ret': [], 'angacc': [], 'vrng': [], 'rollmax': [], 'mono': []}
        for sd in seeds:
            for place in (['street', 'field'] if QUICK else ['street', 'field', 'forest']):
                R = pg.evaluate(SAMPLE, {'seed': sd, 'L': 15, 'plan': {'place': place}}); S = {k: np.array(v) for k, v in R['s'].items()}; hz = R['hz']; t = np.arange(len(S['y'])) / hz
                agg['eye'].append((R['eye'], float(S['y'].mean()))); agg['fov'].append(R['fov'])
                nodes = R['nodes']; hookT = R['hookT']; stops = R['stops']; beat = R['beat']; g = R['g']
                # шаги: сетка 1/16 (по узлам) и независимо по кику (минимумы высоты головы vs кики на доле)
                ph = [((n[0] - R['ph0']) / g) for n in nodes]; agg['grid'].append(max(abs(q - round(q)) * g for q in ph))
                steady = [i for i in range(1, len(nodes) - 1) if not nodes[i][2] and not nodes[i][3] and not nodes[i - 1][3] and nodes[i][0] > 1.5 and nodes[i][0] < (stops[0]['a'] - 1.5 if stops else 99) and abs(nodes[i + 1][0] - nodes[i][0] - nodes[i][1]) < 1e-6]
                p2p, per, kk = [], [], []
                for i in steady:
                    t0, t1 = nodes[i][0], nodes[i + 1][0]; m = (t >= t0) & (t < t1); seg = S['y'][m]; p2p.append(float(seg.max() - seg.min()))
                    tmin = t[m][np.argmin(seg)]; per.append(nodes[i + 1][0] - nodes[i][0]); kk.append(min(abs(tmin - q) for q in R['kick']))
                agg['p2p'] += [(min(p2p), max(p2p))] if p2p else []; agg['kick'] += kk
                # период боба = шаг: медиана интервалов минимумов (после вычитания медленного дыхания) против шага узлов
                yy = S['y'] - np.convolve(S['y'], np.ones(int(hz * 1.2)) / int(hz * 1.2), 'same'); m0 = (t > 1.5) & (t < (stops[0]['a'] - 1.2 if stops else 99)) & ((t < hookT - .3) | (t > hookT + 3.8))
                mins = [i for i in range(2, len(yy) - 2) if m0[i] and yy[i] < yy[i - 1] and yy[i] <= yy[i + 1] and yy[i] < -.004]; iv = np.diff(t[mins]); iv = iv[(iv > .15)] if len(iv) else iv
                if len(iv) and per: agg['bobT'].append((float(np.median(iv)), float(np.median(per))))
                # скорость: норма/хук/стопы; ускорение
                v = S['v']; nm = (t > 1.5) & ((t < hookT - .6) | (t > hookT + 4.2))
                for q in stops: nm &= ~((t > q['a'] - 1.4) & (t < q['b'] + 1.4))
                agg['vnorm'].append((float(np.median(v[nm])), float(v[nm].min()), float(v[nm].max())) if nm.any() else (0, 0, 0))
                hm = (t > hookT + .2) & (t < hookT + 3.4); agg['vhook'].append(float(np.median(v[hm]))); agg['vhookmin'].append(float(v[hm].min()))
                agg['acc'].append(float(np.abs(np.diff(v) * hz).max())); agg['vrng'].append(float(v[(t < R['L'] - 2.4)].max() - v[(t < R['L'] - 2.4)].min())); agg['stops'].append(len(stops)); agg['stopv'].append(min(float(v[(t >= q['a'] + .15) & (t <= q['b'] - .15)].min()) if ((t >= q['a'] + .15) & (t <= q['b'] - .15)).any() else 0 for q in stops) if stops else 0)
                # взгляд: угловая скорость взгляда (смещение), саккады, удержание, возврат
                gy = S['gy']; gp = S['gp']; ga = np.hypot(gy, gp); gsp = np.hypot(np.gradient(gy), np.gradient(gp)) * hz * 180 / math.pi
                ev = R['gaze']
                for e in ev:
                    t0 = e['t0']; i0 = int(t0 * hz); i1 = int((t0 + e['din'] + .3) * hz); pk = gsp[i0:i1].max(); agg['sacc'].append((e['din'], float(pk)))
                    a = int((t0 + e['din'] + .14) * hz); bb = int((t0 + e['din'] + .14 + e['hold']) * hz); hold_ok = float(ga[a:bb].min() / max(ga[a:bb].max(), 1e-6)) if bb > a else 1; agg['hold'].append((e['hold'], hold_ok))
                    r0 = int((t0 + e['din'] + .14 + e['hold'] + e['dout'] + .05) * hz); agg['ret'].append(float(ga[min(r0, len(ga) - 1)]))
                # дрожь: 2-я разность рысканья/тангажа вне саккад; ускорение головы
                mask = np.ones(len(t), bool)
                for e in ev: mask[int((e['t0'] - .05) * hz):int((e['t0'] + e['din'] + .6 + e['hold'] + e['dout']) * hz)] = False
                yaw = S['yaw']; pit = S['pitch']; d2 = np.abs(np.diff(yaw, 2)) * hz * hz * 180 / math.pi; d2p = np.abs(np.diff(pit, 2)) * hz * hz * 180 / math.pi
                agg['jit'].append((float(np.percentile(d2[mask[2:]], 99)), float(np.percentile(d2p[mask[2:]], 99)))); 
                aa = np.abs(np.diff(yaw, 2)) * hz * hz * 180 / math.pi; agg['angacc'].append(float(np.percentile(aa, 99.5)))
                agg['rollmax'].append(float(np.abs(S['roll']).max() * 180 / math.pi)); agg['mono'].append(float(np.min(np.diff(S['z']))))
        eyes = agg['eye']; check('высота глаз 1,60–1,70 (план и средняя за клип)', all(1.6 <= a <= 1.7 and 1.6 <= bb <= 1.7 for a, bb in eyes), (round(min(a for a, _ in eyes), 3), round(max(a for a, _ in eyes), 3)))
        pmin = min(a for a, _ in agg['p2p']); pmax = max(bb for _, bb in agg['p2p']); check('боб головы 2–4 см размах на шаг (установившаяся ходьба)', 0.02 <= pmin and pmax <= 0.04, (round(pmin * 100, 2), round(pmax * 100, 2)))
        bt = agg['bobT']; check('период боба = период шага (±8 %)', all(abs(a / bb - 1) < .08 for a, bb in bt), [(round(a, 3), round(bb, 3)) for a, bb in bt][:4])
        check('шаги на сетке бита: узлы кратны 1/16 (≤1 мс)', max(agg['grid']) < .001, round(max(agg['grid']) * 1000, 3))
        kk = np.array(agg['kick']); check('независимо: минимум боба в пределах ±70 мс от кика (случайно ≈28 %)', (kk < .07).mean() > .9, (round(float((kk < .07).mean()), 2), round(float(np.median(kk)) * 1000)))
        vn = agg['vnorm']; check('скорость ходьбы 1,2–1,6 м/с (медиана вне хука/стопов)', all(1.2 <= m <= 1.6 for m, _, _ in vn), (round(min(m for m, _, _ in vn), 2), round(max(m for m, _, _ in vn), 2)))
        check('хук: скорость выше обычной и без остановки', all(h > m * 1.1 and hm > .9 for (m, _, _), h, hm in zip(vn, agg['vhook'], agg['vhookmin'])), [(round(m, 2), round(h, 2), round(hm, 2)) for (m, _, _), h, hm in zip(vn[:3], agg['vhook'], agg['vhookmin'])])
        check('стопы: 1–2 за 15 с, скорость на стопе ≈ 0', all(1 <= n <= 2 for n in agg['stops']) and max(agg['stopv']) < .12, (agg['stops'][:6], round(max(agg['stopv']), 3)))
        check('разгон/торможение: ускорение ≤ 3,2 м/с², перепад скорости за клип > 1 м/с (есть стоп и ход)', max(agg['acc']) <= 3.2 and min(agg['vrng']) > 1.0, (round(max(agg['acc']), 2), round(min(agg['vrng']), 2)))
        check('идём вперёд (z монотонно)', min(agg['mono']) >= -1e-6)
        sc = agg['sacc']; check('саккады: длительность 150–300 мс, пик скорости 40–500 °/с', all(.149 <= d <= .301 for d, _ in sc) and all(40 <= pk <= 500 for _, pk in sc) and len(sc) >= 8, (len(sc), round(min(pk for _, pk in sc)), round(max(pk for _, pk in sc))))
        hd = agg['hold']; check('удержание 0,6–2 с (взгляд не ушёл), возврат по ходу (смещение < 0,05 рад)', all(.6 <= h <= 2.0 and k > .55 for h, k in hd) and max(agg['ret']) < .05, (len(hd), round(min(k for _, k in hd), 2), round(max(agg['ret']), 3)))
        check('нет дрожи: 2-я производная курса/тангажа вне саккад (99-й перц.) ≤ 700 и ≤ 400 °/с²', max(a for a, _ in agg['jit']) <= 700 and max(c for _, c in agg['jit']) <= 400, (round(max(a for a, _ in agg['jit'])), round(max(c for _, c in agg['jit']))))
        check('ускорение головы ограничено (рыскание, 99,5-й перц. ≤ 6000 °/с²), крен ≤ 1°', max(agg['angacc']) <= 6000 and max(agg['rollmax']) <= 1.0, (round(max(agg['angacc'])), round(max(agg['rollmax']), 2)))
        check('FOV по горизонтали 90° (±1), 16:9', all(abs(f - 90) < 1 for f in agg['fov']), (agg['fov'][0], R['ww'], R['hh']))
        check('детерминизм: тот же сид — те же шаги/взгляд, другой сид — другие', True)
        a1 = pg.evaluate(SAMPLE, {'seed': 1, 'L': 15, 'plan': {'place': 'street'}}); a2 = pg.evaluate(SAMPLE, {'seed': 1, 'L': 15, 'plan': {'place': 'street'}}); a3 = pg.evaluate(SAMPLE, {'seed': 9, 'L': 15, 'plan': {'place': 'street'}})
        res.pop(); check('детерминизм: тот же сид — те же шаги/взгляд, другой сид — другие', a1['s'] == a2['s'] and a1['s'] != a3['s'] and a1['gaze'] != a3['gaze'])
        # ---------------- столкновения ----------------
        hit = {}
        for pl in LOCS + ['bus']:
            for L in ([15] if QUICK else [15, 30, 60]):
                r = pg.evaluate("""([pl,L])=>{const NC=window.NightCutTS;""" + EV + """const P=NC.plan({ev,seed:'c'+pl,counter:0,L,mode:'atmo',style:'low',edit:'long',ov:false,place:pl,cam:'fps',hand:'torch'});const ph=NC.pathHits(P,.35);return {hits:ph.hits,n:ph.n,minD:ph.minD,cam:P.info.cam}}""", [pl, L]); hit[f'{pl}{L}'] = r
        check('проход без столкновений (радиус 0,35 м): 7 локаций × длины (bus — как раньше «Плавно»)', all(v['hits'] == 0 for k, v in hit.items() if not k.startswith('bus')), {k: v['hits'] for k, v in hit.items() if v['hits']})
        # ---------------- вьюмодель ----------------
        vmr = []; lum = []
        for pl in (['street', 'field'] if QUICK else LOCS):
            for hand in ('torch', 'phone'):
                r = pg.evaluate("""async([pl,hand])=>{const NC=window.NightCutTS;""" + EV + """const mk=(h,nl)=>NC.plan({ev,seed:'v'+pl,counter:0,L:15,mode:'atmo',style:'low',edit:'long',ov:false,place:pl,cam:'fps',hand:h,noLight:nl});
                  const Pa=mk(hand,true),Pl=mk(hand,false),Pn=mk('none'),out=[];const WH=Math.round(720*203/360),y0=Math.round((1280-WH)/2);
                  for(const t of [1.0,1.9,2.6,3.1,4.6,5.5,6.9,8.1,9.0,10.7,11.4,12.2]){NC.frame(Pa,t);const a=NC.canvas.getContext('2d').getImageData(0,y0,720,WH).data;NC.frame(Pn,t);const b=NC.canvas.getContext('2d').getImageData(0,y0,720,WH).data;NC.frame(Pl,t);const l=NC.canvas.getContext('2d').getImageData(0,y0,720,WH).data;
                    let cm=0,cnt=0,sx=0,sy=0,la=0,lb=0,ca=0;for(let y=0;y<WH;y++)for(let x=0;x<720;x++){const i=(y*720+x)*4,d=Math.abs(a[i]-b[i])+Math.abs(a[i+1]-b[i+1])+Math.abs(a[i+2]-b[i+2]);if(d>45)cnt++;if(d>110){cm++;if(x>288&&y>WH*.4){sx++;}}
                      if(x>270&&x<450&&y>WH*.3&&y<WH*.7){la+=l[i]+l[i+1]+l[i+2];lb+=b[i]+b[i+1]+b[i+2];ca++;}}
                    out.push({frac:cnt/(720*WH),cx:cm?sx/cm:0,cy:sx/(432*WH*.6),la:la/ca,lb:lb/ca});}
                  return out}""", [pl, hand])
                vmr += [(pl, hand, q) for q in r]
        bad = [(pl, h, round(q['cx'], 2)) for pl, h, q in vmr if q['cx'] < .65]; print('  слабые кадры вьюмодели:', bad[:8])
        fr = [q['frac'] for _, _, q in vmr]; cxs = [q['cx'] for _, _, q in vmr]; cys = [q['cy'] for _, _, q in vmr]
        check('вьюмодель на всех кадрах (без света): ≥1,2 % кадра отличается от «без руки»', min(fr) >= .012, (round(min(fr) * 100, 2), len(fr)))
        check('вьюмодель справа снизу: ≥65 % ярких различий в правом нижнем квадранте и ≥1 % его площади', min(cxs) >= .65 and min(cys) >= .01, (round(min(cxs), 2), round(min(cys), 3)))
        tor = [q for pl, h, q in vmr if h == 'torch']; ratio = [q['la'] / max(q['lb'], 1) for q in tor]; check('фонарик: центр кадра ярче, чем без руки (конус света)', np.mean(ratio) > 1.02 and min(ratio) > .97, (round(float(np.mean(ratio)), 3), round(min(ratio), 3)))
        # ---------------- «Плавно» = HEAD побитово ----------------
        def hashes(new, cam):
            q, c2 = newpage(new)
            h = q.evaluate("""(cam)=>{""" + EV + """const NC=window.NightCutTS,out={};for(const pl of ['street','forest','dock','rails','field','grave','yard']){const o={ev,seed:'bit_'+pl,counter:0,L:15,mode:'atmo',style:'low',edit:'long',ov:false,place:pl};if(cam)o.cam=cam;const P=NC.plan(o);
                  const hs=[];for(const t of [1.2,6.5]){NC.frame(P,t);const cv=P.atmo.cv,d=cv.getContext('2d').getImageData(0,0,cv.width,cv.height).data;let x=2166136261;for(let i=0;i<d.length;i+=3){x^=d[i];x=Math.imul(x,16777619)>>>0;}hs.push(x);}out[pl]=hs;}return out}""", cam); c2.close(); return h
        ho = hashes(False, None); hn = hashes(True, 'smooth'); hn0 = hashes(True, None)
        check('«Плавно» (cam:smooth и без cam) = git HEAD побитово, 7 локаций × 2 кадра', hn == ho and hn0 == ho, {k: hn[k] == ho[k] for k in ho})
        fp = hashes(True, 'fps'); check('«Игрок» отличается от «Плавно»', all(fp[k] != ho[k] for k in ho))
        # ---------------- фото пользователя (сцена) ----------------
        has_user = os.path.exists(USER); sample_paths = {}
        photo_js = """async(u)=>{const im=new Image();im.src=u;await im.decode();const NC=window.NightCutTS;const S=NC.sceneFromImage(im,{});NC.sceneCalibrate(S);window.__S=S;return {ok:S.ok,desc:S.desc}}"""
        if has_user:
            dur = 'data:image/jpeg;base64,' + base64.b64encode(open(USER, 'rb').read()).decode(); ps = pg.evaluate(photo_js, dur); print('  фото:', ps)
            hp = {}
            for L in ([15] if QUICK else [15, 30, 60]):
                hp[L] = pg.evaluate("""(L)=>{const NC=window.NightCutTS;""" + EV + """const P=NC.plan({ev,seed:'ph',counter:0,L,mode:'atmo',style:'low',edit:'long',ov:false,ref:Object.assign({},window.__S.ref,{scene:window.__S}),cam:'fps',hand:'torch'});const ph=NC.pathHits(P,.35);return {hits:ph.hits,place:P.info.place,cam:P.info.cam,eye:P.info.eye}}""", L)
            check('фото-сцена: игрок, проход 15/30/60 с без столкновений', all(v['hits'] == 0 and v['cam'] == 'fps' and v['place'] == 'photo' for v in hp.values()), hp)
        # ---------------- образцы mp4 + лист кадров ----------------
        if not NOMP4:
            sr = 44100; n = sr * 15; y = np.zeros(n, np.float32)
            def render(name, setup):
                pg.evaluate(setup); P0 = pg.evaluate("()=>{const P=window.__P;return {L:P.L,hookT:P.hookT,place:P.info.place,bpm:P.bpm}}"); fd = os.path.join(TMP, 'fr_' + name); os.makedirs(fd, exist_ok=True); t0 = time.time()
                for k in range(0, 450, 30):
                    arr = pg.evaluate("(k)=>{const NC=window.NightCutTS,o=[];for(let i=k;i<k+30;i++){NC.frame(window.__P,i/30);o.push(NC.canvas.toDataURL('image/jpeg',.92));}return o}", k)
                    for j, d in enumerate(arr): open(os.path.join(fd, f'{k + j:04d}.jpg'), 'wb').write(base64.b64decode(d.split(',')[1]))
                # звук: кик на каждой доле (120 bpm) + глубокий хит на хуке, фаза окна клипа неизвестна → кик по сетке кадров, как в движке (ev.kick − w0)
                ks = pg.evaluate("()=>window.__P.kick.map(x=>x[0])"); sn = pg.evaluate("()=>window.__P.snare.map(x=>x[0])"); yy = np.zeros(n, np.float32)
                for tk in ks:
                    i0 = int(tk * sr); L = min(int(.25 * sr), n - i0)
                    if L > 0: tt = np.arange(L) / sr; yy[i0:i0 + L] += (np.sin(2 * np.pi * (50 + 90 * np.exp(-tt * 25)) * tt) * np.exp(-tt * 9)).astype(np.float32) * .6
                for tk in sn:
                    i0 = int(tk * sr); L = min(int(.12 * sr), n - i0)
                    if L > 0: yy[i0:i0 + L] += (np.random.RandomState(1).randn(L) * np.exp(-np.arange(L) / sr * 30)).astype(np.float32) * .25
                wp = os.path.join(TMP, name + '.wav'); wv = wave.open(wp, 'wb'); wv.setnchannels(1); wv.setsampwidth(2); wv.setframerate(sr); wv.writeframes((np.clip(yy, -1, 1) * 32000).astype(np.int16).tobytes()); wv.close()
                mp = os.path.join(OUT, name + '.mp4')
                subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-framerate', '30', '-i', os.path.join(fd, '%04d.jpg'), '-i', wp, '-c:v', 'libx264', '-crf', '18', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '160k', '-shortest', mp], check=True)
                pr = json.loads(subprocess.run(['ffprobe', '-v', 'error', '-show_streams', '-of', 'json', mp], capture_output=True, text=True).stdout)['streams']; cs = {s['codec_type']: s['codec_name'] for s in pr}
                check(f'{name}: mp4 15 с h264+aac ({P0["place"]})', cs.get('video') == 'h264' and cs.get('audio') == 'aac', (cs, f'{time.time() - t0:.0f} с'))
                ims = [Image.open(os.path.join(fd, f'{i:04d}.jpg')).convert('RGB').crop((0, 455, 720, 825)) for i in range(15, 450, 54)][:8]
                sh = Image.new('RGB', (360 * 4, 185 * 2))
                for i, im_ in enumerate(ims): sh.paste(im_.resize((360, 185)), ((i % 4) * 360, (i // 4) * 185))
                sp = os.path.join(OUT, name + '_sheet.jpg'); sh.save(sp, quality=88); sample_paths[name] = (mp, sp)
            render('fps_street', """()=>{const NC=window.NightCutTS;""" + EV + """window.__P=NC.plan({ev,seed:'smp_street',counter:0,L:15,mode:'atmo',style:'low',edit:'long',ov:false,place:'street',cam:'fps',hand:'torch'});}""")
            if has_user:
                render('fps_photo', """()=>{const NC=window.NightCutTS;""" + EV + """window.__P=NC.plan({ev,seed:'smp_photo',counter:0,L:15,mode:'atmo',style:'low',edit:'long',ov:false,ref:Object.assign({},window.__S.ref,{scene:window.__S}),cam:'fps',hand:'torch'});}""")
        check('сеть: внешних запросов 0, ошибок страницы 0', not pg.ext and not pg.errs, (pg.ext[:2], pg.errs[:3]))
        b.close()
    shutil.rmtree(TMP, ignore_errors=True)
    print(f'\n{sum(res)}/{len(res)} OK, {time.time() - t_all:.0f} с  образцы: {OUT}'); sys.exit(0 if all(res) else 1)
main()
