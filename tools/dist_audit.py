#!/usr/bin/env python3
"""v7: замер искажений без ушей. 12 профилей x 4 варианта подсказки (чисто / норм / грязно / биткраш), один сид на профиль.
Метрики трека: HF = доля энергии 3-10 кГц (дБ от полной), центроид (Гц), крест-фактор RMS (дБ), «верх выше сухого» = HF варианта минус HF «чисто»;
хук > остальное (K-взвеш. LUFS секций), сборка (с), LUFS, истинный пик, клипы. Плюс THD типов (distTest) на синусе.
Запуск: python3 tools/dist_audit.py [--out f.json] [--cmp before.json] [--seeds 1] [--mp3 папка]   (playwright, numpy, soundfile, scipy, ffmpeg)"""
import sys, os, json, base64, re, subprocess, threading, http.server, functools, argparse, time
import numpy as np, soundfile as sf
from scipy.signal import welch
from playwright.sync_api import sync_playwright
ap = argparse.ArgumentParser(); ap.add_argument('--out', default='/tmp/dist_audit.json'); ap.add_argument('--cmp'); ap.add_argument('--seeds', type=int, default=1); ap.add_argument('--keep', default=''); ap.add_argument('--only', default='')
A = ap.parse_args()
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app')
PROF = [('phonk', 'darkphonk'), ('glitchcore', 'glitchcore'), ('hyperpop dreamy', 'hyperpop'), ('rage', 'rage'), ('plugg', 'plugg'), ('lofi chill', 'lofi'), ('drill', 'drill'), ('jumpstyle', 'jump'), ('cinematic piano', 'cinematic'), ('breakbeat', 'dnb'), ('ambient', 'ambient'), ('experimental', 'experimental')]
VAR = [('clean', ' clean'), ('normal', ''), ('dirty', ' distort dirty'), ('crush', ' bitcrush')]
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a, **k): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=ROOT)); threading.Thread(target=srv.serve_forever, daemon=True).start()
url = f'http://127.0.0.1:{srv.server_port}/index.html'; LIBURL = f'http://127.0.0.1:{srv.server_port}/lib/'
JS = """async([pr,seed])=>{const r=await TSL.generate(pr,{seed,noStore:true});const b=TSL.wavBlob(r.L,r.R),u=new Uint8Array(await b.arrayBuffer());let s='';for(let i=0;i<u.length;i+=32768)s+=String.fromCharCode.apply(null,u.subarray(i,i+32768));return {b64:btoa(s),info:{secs:r.info.secs,ms:r.info.ms,lufs:r.info.lufs,tp:r.info.tp,dist:r.info.dist,line:r.info.line,pid:r.info.pid,crushBits:r.info.crushBits||null}}}"""
def band(f, P, lo, hi): return P[(f >= lo) & (f < hi)].sum()
def metrics(x, sr):
    m = x.mean(1); f, P = welch(m, sr, nperseg=4096); tot = P.sum() + 1e-20
    hf = 10 * np.log10(band(f, P, 3000, 10000) / tot + 1e-12); hf2 = 10 * np.log10(band(f, P, 6000, 14000) / tot + 1e-12); cen = float((f * P).sum() / tot)
    rms = np.sqrt((m ** 2).mean()); st = []
    n = int(sr * .4)
    for i in range(0, len(m) - n, n): st.append(np.sqrt((m[i:i + n] ** 2).mean()))
    st = np.array(st); crest = 20 * np.log10(np.abs(m).max() / (rms + 1e-9)); crest_s = 20 * np.log10(np.percentile(st, 95) / (np.percentile(st, 20) + 1e-9))
    return dict(hf=float(hf), hf2=float(hf2), cen=cen, crest=float(crest), pk=float(20 * np.log10(np.abs(x).max())), clip=int((np.abs(x) >= .999).sum()), spread=float(crest_s))
def ff_loud(path):
    t = subprocess.run(['ffmpeg', '-nostats', '-i', path, '-af', 'ebur128=peak=true', '-f', 'null', '-'], capture_output=True, text=True).stderr
    return float(re.findall(r'I:\s+(-?[\d.]+) LUFS', t)[-1]), float(re.findall(r'Peak:\s+(-?[\d.]+) dBFS', t)[-1])
tmp = '/tmp/_da'; os.makedirs(tmp, exist_ok=True)
res = {}
only = set(A.only.split(',')) if A.only else None
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox'])
    ctx = b.new_context(); ctx.add_init_script(f"window.TS_LIB_BASE='{LIBURL}'"); pg = ctx.new_page(); pg.on('pageerror', lambda e: print('PAGE ERROR', str(e)[:200])); pg.goto(url); pg.wait_for_function('window.TSL', timeout=20000)
    # THD по типам
    thd = {}
    for t in pg.evaluate('TSL.DT'):
        row = []
        for a in (.3, .6, .9):
            x = np.frombuffer(base64.b64decode(pg.evaluate('([t,a])=>TSL.distTest(t,a,220)', [t, a])), dtype=np.float32).astype(float)[:44100]; X = np.abs(np.fft.rfft(x)); f1 = X[220]
            hs = np.sqrt(sum(X[220 * k] ** 2 for k in range(2, 40) if 220 * k < len(X))); hi = np.sqrt((X[3000:10000] ** 2).sum()); row.append((float(20 * np.log10(hs / f1 + 1e-9)), float(20 * np.log10(hi / f1 + 1e-9))))
        thd[t] = row
    res['thd'] = thd
    for k in range(A.seeds):
        for pr, pid in PROF:
            if only and pid not in only: continue
            seed = 500 + 17 * PROF.index((pr, pid)) + 1000 * k
            for vn, suf in VAR:
                t0 = time.time(); r = pg.evaluate(JS, [pr + suf, seed]); path = f'{tmp}/{pid}_{vn}_{seed}.wav'; open(path, 'wb').write(base64.b64decode(r['b64']))
                x, sr = sf.read(path); mt = metrics(x, sr); I, tp = ff_loud(path); inf = r['info']; secs = []
                for s_ in inf['secs']:
                    seg = x[int(s_['t0'] * sr):int(s_['t1'] * sr)]; sf.write(f'{tmp}/_seg.wav', seg, sr); secs.append((s_['name'], ff_loud(f'{tmp}/_seg.wav')[0]))
                hook = np.mean([l for n, l in secs if n == 'hook']); low = np.mean([l for n, l in secs if n in ('intro', 'verse', 'break', 'outro')])
                mt.update(lufs=I, tp=tp, hook_gt=bool(hook > low), ms=inf['ms'] / 1000, types=(inf['dist'] or {}).get('types'), dk=(inf['dist'] or {}).get('dk')); res[f'{pid}|{vn}|{seed}'] = mt
                if A.keep: os.makedirs(A.keep, exist_ok=True); subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', path, '-b:a', '192k', f'{A.keep}/{pid}_{vn}_{seed}.mp3'])
                print(f"{pid:12s} {vn:7s} HF {mt['hf']:6.1f} дБ HF2 {mt['hf2']:6.1f} цент {mt['cen']:6.0f} Гц крест {mt['crest']:5.1f} LUFS {I:5.1f} tp {tp:5.1f} клипов {mt['clip']} хук>{'да' if mt['hook_gt'] else 'НЕТ'} {mt['ms']:.1f} с {mt['types']}", flush=True)
    b.close()
json.dump(res, open(A.out, 'w'), ensure_ascii=False)
def agg(R):
    o = {}
    for vn, _ in VAR:
        ks = [k for k in R if k != 'thd' and k.split('|')[1] == vn]
        if not ks: continue
        o[vn] = {m: float(np.mean([R[k][m] for k in ks])) for m in ('hf', 'hf2', 'cen', 'crest', 'lufs', 'tp', 'ms', 'spread')}; o[vn]['clip'] = sum(R[k]['clip'] for k in ks); o[vn]['hook_bad'] = sum(not R[k]['hook_gt'] for k in ks); o[vn]['max_ms'] = max(R[k]['ms'] for k in ks); o[vn]['n'] = len(ks)
    return o
def show(tag, o):
    print(f'\n== {tag} ==\nвариант   HF3-10к  HF6-14к  центроид  крест  разброс  LUFS   tp   сборка(макс)  клипов  хук<=')
    for vn, v in o.items(): print(f"{vn:8s} {v['hf']:7.1f} {v['hf2']:8.1f} {v['cen']:8.0f} {v['crest']:7.1f} {v['spread']:7.1f} {v['lufs']:6.1f} {v['tp']:5.1f} {v['ms']:5.1f} ({v['max_ms']:.1f}) {v['clip']:6d} {v['hook_bad']:5d}")
    if 'clean' in o: print('верх выше сухого (HF варианта − HF «чисто»): ' + ', '.join(f"{vn} {v['hf'] - o['clean']['hf']:+.1f} дБ" for vn, v in o.items() if vn != 'clean'))
cur = agg(res); show('сейчас', cur)
print('\nTHD (гармоники 2-40 / энергия 3-10 кГц, дБ от основной) при силе .3/.6/.9:')
for t, row in thd.items(): print(f'  {t:6s} ' + '  '.join(f'{h:6.1f}/{v:6.1f}' for h, v in row))
if A.cmp:
    old = json.load(open(A.cmp)); show('было', agg(old))
    print('\nTHD было:'); 
    for t, row in old['thd'].items(): print(f'  {t:6s} ' + '  '.join(f'{h:6.1f}/{v:6.1f}' for h, v in row))
