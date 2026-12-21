#!/usr/bin/env python3
"""v61: аудит «убитого/тусклого» звука: тот же набор треков (Авто/Новое/жанры × сиды), метрики спектра/динамики финала, до-мастера и шин (opts.tap).
Метрики (дБ относительно полосы 60–250 Гц, энергия октавных полос): pres = 2–5 кГц, air = 8–16 кГц, mud = 200–500 Гц к полному, tilt = наклон октавной энергии 100 Гц–10 кГц (дБ/окт),
centroid, rolloff95, LUFS/TP/PLR, crest, punch_hf/lf (p95−p50 10-мс кадров в 2–8 кГц и 40–150 Гц: чем больше, тем «бьёт»), ширина (side/mid, >2 кГц).
Ориентиры для громкого рэп/трэп/фонк мастера (практика мастеринга, не корпус): −9…−8 LUFS, TP ≤ −1, pres −14…−7 дБ, air −24…−14 дБ, mud ≤ −9 дБ к полному, tilt −3…−1,5 дБ/окт (октавная энергия), centroid 1,3–3,0 кГц, PLR 7–10 дБ.
Запуск: python3 tools/bright_audit.py OUT [--app DIR] [--set main|quick] [--stages] [--json f] [--cmp before.json] [--mp3 DIR --pairs]
  OUT — папка (держать в /dev/shm). --stages: для 6 треков метрики по шагам мастера и шинам."""
import sys, os, json, base64, subprocess, threading, http.server, functools, time
import numpy as np
from scipy import signal
HERE = os.path.dirname(os.path.abspath(__file__)); a = sys.argv[1:]
arg = lambda k, d=None: a[a.index(k) + 1] if k in a else d
OUT = a[0] if a and not a[0].startswith('--') else '/dev/shm/br'; os.makedirs(OUT, exist_ok=True)
APP = arg('--app', os.path.join(HERE, '..', 'app')); SET = arg('--set', 'main'); STAGES = '--stages' in a; JSON = arg('--json'); CMP = arg('--cmp'); MP3 = arg('--mp3'); DUMP = arg('--dump')
SR = 44100; XO = json.loads(arg('--opts', '{}')); PRE = arg('--pre')
SETS = {'main': [('auto', s) for s in (1, 2, 3)] + [('new', s) for s in (1, 2, 3)] + [(g, s) for g in ('darktrap', 'rage', 'darkphonk', 'memphis', 'drilluk', 'lofi', 'cloud', 'breakcore', 'bitcrush', 'jersey', 'hyperpop') for s in (1, 2)],
        'quick': [('auto', 1), ('darktrap', 1), ('lofi', 1)], 'six': [('auto', 1), ('rage', 1), ('darkphonk', 1), ('lofi', 1), ('breakcore', 1), ('hyperpop', 1)]}
GROUP = {'auto': 'auto/new', 'new': 'auto/new', 'darktrap': 'trap', 'rage': 'trap', 'darkphonk': 'phonk', 'memphis': 'phonk', 'drilluk': 'drill', 'lofi': 'soft', 'cloud': 'soft', 'breakcore': 'fast/crush', 'bitcrush': 'fast/crush', 'jersey': 'club', 'hyperpop': 'club'}
BANDS = {'sub': (30, 60), 'bass': (60, 250), 'mud': (200, 500), 'mid': (500, 2000), 'pres': (2000, 5000), 'bril': (5000, 10000), 'air': (8000, 16000)}
def lufs(x2):
    import pyloudnorm as pl
    return pl.Meter(SR).integrated_loudness(x2.T)
def tpk(x2):
    y = signal.resample_poly(x2, 4, 1, axis=1); return 20 * np.log10(np.abs(y).max() + 1e-9)
def bandE(f, P, lo, hi):
    m = (f >= lo) & (f < hi); return float(np.trapezoid(P[m], f[m]) + 1e-20)
def frames(x, n):
    k = len(x) // n; return x[:k * n].reshape(k, n)
def metrics(L, R):
    M = (L + R) * .5; S = (L - R) * .5; x2 = np.stack([L, R]); o = {}
    f, P = signal.welch(M, SR, nperseg=8192); E = {k: bandE(f, P, *v) for k, v in BANDS.items()}; tot = bandE(f, P, 20, 20000)
    db = lambda v: 10 * np.log10(v); b = E['bass']
    o['pres'] = db(E['pres'] / b); o['air'] = db(E['air'] / b); o['sub'] = db(E['sub'] / b); o['mud'] = db(E['mud'] / tot); o['mid'] = db(E['mid'] / b)
    cs = [(100 * 2 ** i, 100 * 2 ** (i + 1)) for i in range(0, 7) if 100 * 2 ** (i + 1) <= 12800]; ev = np.array([db(bandE(f, P, lo, hi)) for lo, hi in cs]); o['tilt'] = float(np.polyfit(np.arange(len(ev)), ev, 1)[0])
    o['centroid'] = float((f * P).sum() / P.sum()); c = np.cumsum(P) / P.sum(); o['roll95'] = float(f[np.searchsorted(c, .95)])
    o['lufs'] = float(lufs(x2)); o['tp'] = float(tpk(x2)); o['plr'] = o['tp'] - o['lufs']
    pk = np.abs(M).max(); rms = np.sqrt((M ** 2).mean()); o['crest'] = float(20 * np.log10(pk / (rms + 1e-9)))
    n10 = int(.01 * SR)
    for nm, (lo, hi) in (('hf', (2000, 8000)), ('lf', (40, 150))):
        sos = signal.butter(4, [lo, hi], 'band', fs=SR, output='sos'); y = signal.sosfilt(sos, M); e = np.sqrt((frames(y, n10) ** 2).mean(1)) + 1e-9; e = 20 * np.log10(e)
        o['punch_' + nm] = float(np.percentile(e, 95) - np.percentile(e, 50))
    n4 = int(.4 * SR); fr = frames(M, n4); o['crest_st'] = float(np.median(20 * np.log10(np.abs(fr).max(1) / (np.sqrt((fr ** 2).mean(1)) + 1e-9))))
    sh = signal.sosfilt(signal.butter(2, 2000, 'hp', fs=SR, output='sos'), S); mh = signal.sosfilt(signal.butter(2, 2000, 'hp', fs=SR, output='sos'), M)
    o['side'] = float(10 * np.log10((S ** 2).mean() / ((M ** 2).mean() + 1e-12) + 1e-12)); o['side_hf'] = float(10 * np.log10((sh ** 2).mean() / ((mh ** 2).mean() + 1e-12) + 1e-12))
    return {k: round(float(v), 2) for k, v in o.items()}
JS = """async([pr,seed,genre,stages,xo])=>{
 const o=Object.assign({seed,noStore:true,genre,tap:stages},xo);const r=await TSL.generate(pr,o);const b64=(L)=>{const u=new Int16Array(L.length);for(let i=0;i<L.length;i++){const v=L[i]*32767;u[i]=v>32767?32767:v<-32768?-32768:v|0}let s='';const w=new Uint8Array(u.buffer);for(let i=0;i<w.length;i+=8192)s+=String.fromCharCode.apply(null,w.subarray(i,i+8192));return btoa(s)};
 const f32=(L)=>{const u=new Int16Array(L.length);const m=Math.max(1e-6,L.reduce?0:0);return 0};
 const out={L:b64(r.L),R:b64(r.R),info:{lufs:r.info.lufs,tp:r.info.tp,peak:r.info.peak,gen:r.info.gen?{id:r.info.gen.id,name:r.info.gen.name}:null,pid:r.info.pid,bpm:r.info.bpm,dist:r.info.dist,dur:r.info.dur,line:r.info.line,ms:r.info.ms,prof:r.info.profile,mcol:r.info.dist&&r.info.dist.master}};
 if(stages&&TSL.tap){const T=TSL.tap;const mid=(A,B)=>{const m=new Float32Array(A.length);for(let i=0;i<m.length;i++)m[i]=(A[i]+(B?B[i]:A[i]))*.5;return m};
  const sc=(m,g)=>{const x=new Float32Array(m.length);for(let i=0;i<x.length;i++)x[i]=m[i]*g;return x};
  out.st={};const mx=(x)=>{let p=0;for(let i=0;i<x.length;i+=5)p=Math.max(p,Math.abs(x[i]));return p};
  const put=(k,x)=>{const p=Math.max(mx(x),1e-6);const g=.9/p;out.st[k]={g:g,d:b64(sc(x,g))}};
  put('drums',T.drums);put('music',mid(T.music,T.musicR));put('bass',T.bass);put('verb',T.verb);out.st.gains=T.gains;
  put('pre',mid(T.pre[0],T.pre[1]));for(const s of (T.mM||[]))put(s[0],mid(s[1],s[2]));}
 return out}"""
def dec(s): return np.frombuffer(base64.b64decode(s), dtype=np.int16).astype(np.float32) / 32767
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *x, **k): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=APP)); threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f'http://127.0.0.1:{srv.server_port}/index.html'; LIBU = f'http://127.0.0.1:{srv.server_port}/lib/'
from playwright.sync_api import sync_playwright
res = {}
def run(items, stages_for=()):
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox'])
        ctx = b.new_context(viewport={'width': 420, 'height': 900}); ctx.add_init_script(f"window.TS_LIB_BASE='{LIBU}'"); ctx.add_init_script(PRE) if PRE else None; pg = ctx.new_page(); pg.on('pageerror', lambda e: print('PAGE ERROR', str(e)[:200]))
        pg.goto(URL); pg.wait_for_function('!!window.TSL', timeout=60000)
        for g, s in items:
            key = f'{g}_{s}'; t0 = time.time(); st = (key in stages_for) or (STAGES and False)
            try: r = pg.evaluate(JS, ['', s, g, bool(st), XO])
            except Exception as e: print('FAIL', key, str(e)[:200]); continue
            L, R = dec(r['L']), dec(r['R']); m = metrics(L, R); m['grp'] = GROUP.get(g, g); m['info'] = {k: r['info'][k] for k in ('gen', 'pid', 'bpm', 'ms', 'dur')}
            if MP3:
                import soundfile as sf; n = int(25 * SR); i0 = int(min(len(L) - n, max(0, .35 * len(L)))); sf.write(os.path.join('/dev/shm', f'_t_{key}.wav'), np.stack([L[i0:i0 + n], R[i0:i0 + n]], 1), SR)
                os.makedirs(MP3, exist_ok=True); subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', f'/dev/shm/_t_{key}.wav', '-b:a', '160k', os.path.join(MP3, key + '.mp3')]); os.remove(f'/dev/shm/_t_{key}.wav')
            if st and 'st' in r:
                sm = {}
                for k, v in r['st'].items():
                    if k == 'gains': continue
                    x = dec(v['d']); sm[k] = metrics(x, x)
                    if DUMP: os.makedirs(DUMP, exist_ok=True); np.savez_compressed(os.path.join(DUMP, f'{key}_{k}.npz'), x=(x * 32767).astype(np.int16), g=v['g'])
                m['stages'] = sm; m['gains'] = r['st']['gains']
                if DUMP: json.dump(m['gains'], open(os.path.join(DUMP, f'{key}_gains.json'), 'w'))
            res[key] = m; print(f"{key:14s} {m['grp']:10s} LUFS {m['lufs']:6.1f} TP {m['tp']:5.1f} pres {m['pres']:6.1f} air {m['air']:6.1f} mud {m['mud']:6.1f} tilt {m['tilt']:5.2f} cen {m['centroid']:6.0f} crest {m['crest']:5.1f} pHF {m['punch_hf']:5.1f} pLF {m['punch_lf']:5.1f}  {time.time()-t0:4.1f}s", flush=True)
        b.close()
items = SETS[SET]; sf = [f'{g}_{s}' for g, s in SETS['six']] if STAGES else []
run(items, sf)
KEYS = ['lufs', 'tp', 'plr', 'pres', 'air', 'mud', 'tilt', 'centroid', 'roll95', 'crest', 'crest_st', 'punch_hf', 'punch_lf', 'side', 'side_hf']
def table(R, title):
    print('\n==', title); gs = sorted({v['grp'] for v in R.values()}); print('grp        n ' + ' '.join(f'{k:>8s}' for k in KEYS))
    for g in gs + ['ALL']:
        rows = [v for v in R.values() if g == 'ALL' or v['grp'] == g]; print(f'{g:10s} {len(rows):2d} ' + ' '.join(f"{np.mean([r[k] for r in rows]):8.2f}" for k in KEYS))
table(res, 'метрики')
if STAGES:
    print('\n== стадии (6 треков, среднее): pres air mud centroid crest punch_hf')
    names = ['drums', 'music', 'bass', 'verb', 'pre', 'm0_in', 'm1_dirt', 'm2_color', 'm3_shelf', 'm4_mudmono', 'm5_comp', 'm6_final']
    for n in names:
        rows = [v['stages'][n] for v in res.values() if 'stages' in v and n in v['stages']]
        if rows: print(f'{n:11s} ' + ' '.join(f"{k}={np.mean([r[k] for r in rows]):7.2f}" for k in ('pres', 'air', 'mud', 'centroid', 'crest', 'punch_hf', 'punch_lf', 'lufs')))
if JSON: json.dump(res, open(JSON, 'w'), indent=1)
if CMP:
    B = json.load(open(CMP)); common = [k for k in res if k in B]; print('\n== до → после (среднее по группам)')
    gs = sorted({res[k]['grp'] for k in common}) + ['ALL']
    for g in gs:
        ks = [k for k in common if g == 'ALL' or res[k]['grp'] == g]; print(f'{g:10s} n={len(ks)} ' + ' '.join(f"{m}:{np.mean([B[k][m] for k in ks]):.1f}→{np.mean([res[k][m] for k in ks]):.1f}" for m in ('pres', 'air', 'mud', 'tilt', 'centroid', 'crest', 'punch_hf', 'lufs', 'tp')))
