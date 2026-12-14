#!/usr/bin/env python3
"""v28: образцы «ear-worm бита» + замер шва цикла.
python3 tools/ear_test.py OUT_DIR [--root app_dir] [--only 1,3] [--prefix s]
Рендерит 6 подсказок (rage trap, phonk, dreamy, lofi, drill, experimental) в OUT_DIR/s1..s6.mp3 (+ s*_loop.mp3 — трек дважды подряд, чтобы услышать шов), s*.json (info.ear)
и считает шов (конец → начало): разница RMS последней/первой секунды, центроид, хрома-сходство 2 с до/после шва (с базой «случайные окна»), скачок на стыке против обычной разности, тишина в последних 250 мс."""
import sys, os, json, base64, subprocess, re, threading, http.server, functools
import numpy as np, soundfile as sf, librosa
from playwright.sync_api import sync_playwright
a = sys.argv[1:]; OUT = a[0]; arg = lambda k, d=None: a[a.index(k) + 1] if k in a else d
ROOT = arg('--root') or os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'); ONLY = [int(x) for x in arg('--only', '1,2,3,4,5,6').split(',')]; PFX = arg('--prefix', 's')
RUNS = [('rage trap', 11), ('phonk dark', 23), ('dreamy', 35), ('lofi chill', 47), ('drill', 59), ('experimental weird glitch', 71)]
os.makedirs(OUT, exist_ok=True)
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a, **k): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=ROOT)); threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f'http://127.0.0.1:{srv.server_port}/index.html'; LIB = f'http://127.0.0.1:{srv.server_port}/lib/'
JS = """async([pr,seed])=>{const t0=performance.now();const r=await TSL.generate(pr,{seed,noStore:true});const b=TSL.wavBlob(r.L,r.R),u=new Uint8Array(await b.arrayBuffer());let s='';for(let i=0;i<u.length;i+=32768)s+=String.fromCharCode.apply(null,u.subarray(i,i+32768));
 const I=r.info;return{b64:btoa(s),ms:performance.now()-t0,info:{line:I.line,profile:I.profile,pid:I.pid,bpm:I.bpm,key:I.key,lufs:I.lufs,peak:I.peak,dur:I.dur,ear:I.ear,inst:I.inst,instM:I.instM,form:I.form,mkind:I.mkind,fx:I.fx,loopPre:I.loopPre,ms:I.ms}}}"""
def seam(x, sr, bar):
    m = x.mean(1) if x.ndim > 1 else x; n = len(m); o = {}
    rms = lambda v: float(20 * np.log10(np.sqrt(np.mean(v ** 2)) + 1e-9)); w = sr
    o['rms_end1s'] = rms(m[-w:]); o['rms_start1s'] = rms(m[:w]); o['rms_d'] = abs(o['rms_end1s'] - o['rms_start1s'])
    last250 = rms(m[-sr // 4:]); hop = sr // 4; wins = [rms(m[i:i + hop]) for i in range(0, n - hop, hop)]; o['end250_vs_median'] = last250 - float(np.median(wins))
    cen = lambda v: float(np.sum(np.fft.rfftfreq(len(v), 1 / sr) * np.abs(np.fft.rfft(v * np.hanning(len(v))))) / (np.sum(np.abs(np.fft.rfft(v * np.hanning(len(v))))) + 1e-9)); o['cen_end'] = cen(m[-w:]); o['cen_start'] = cen(m[:w]); o['cen_ratio'] = o['cen_end'] / o['cen_start']
    y = librosa.resample(m.astype(np.float32), orig_sr=sr, target_sr=22050); k = 2 * 22050; ch = lambda v: librosa.feature.chroma_stft(y=v, sr=22050, n_fft=4096, hop_length=2048).mean(1)
    cs = lambda p, q: float(np.dot(p, q) / (np.linalg.norm(p) * np.linalg.norm(q) + 1e-9)); ce, cb = ch(y[-k:]), ch(y[:k]); o['chroma_seam'] = cs(ce, cb)
    bl = int(bar * 22050); bc = [ch(y[i:i + bl]) for i in range(0, len(y) - bl, bl)]; cons = [cs(bc[i], bc[i + 1]) for i in range(len(bc) - 1)]; o['chroma_bar_seam'] = cs(bc[-1], bc[0]); c43 = [cs(bc[i], bc[i + 1]) for i in range(len(bc) - 1) if i % 4 == 3]; o['chroma_bar_4to1'] = float(np.mean(c43)) if c43 else 0.0; o['chroma_bar_consec_mean'] = float(np.mean(cons)); o['chroma_bar_consec_p10'] = float(np.percentile(cons, 10))
    g = np.mean(bc, 0); fits = [cs(c_, g) for c_ in bc]; o['fit_end2'] = float(np.mean(fits[-2:])); o['fit_start2'] = float(np.mean(fits[:2])); o['fit_p10'] = float(np.percentile(fits, 10)); o['fit_mean'] = float(np.mean(fits))
    rng = np.random.default_rng(3); sims = []
    for _ in range(40):
        i, j = rng.integers(0, len(y) - k, 2); sims.append(cs(ch(y[i:i + k]), ch(y[j:j + k])))
    o['chroma_random'] = float(np.mean(sims))
    loop = np.concatenate([m[-4096:], m[:4096]]); d = np.abs(np.diff(loop)); c = 4095; seamv = float(d[c - 1:c + 2].max()); ref = np.concatenate([d[:c - 8], d[c + 8:]]); o['click_ratio'] = seamv / (float(np.percentile(ref, 99.9)) + 1e-9); o['click_abs'] = seamv; o['jump'] = float(abs(m[0] - m[-1]))
    return o
res = {}
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox']); ctx = b.new_context(); ctx.add_init_script(f"window.TS_LIB_BASE='{LIB}'"); pg = ctx.new_page(); pg.on('pageerror', lambda e: print('PAGEERR', str(e)[:200])); pg.goto(URL); pg.wait_for_function('!!window.TSL', timeout=60000)
    for k in ONLY:
        pr, seed = RUNS[k - 1]; r = pg.evaluate(JS, [pr, seed]); name = f'{PFX}{k}'; wav = f'{OUT}/{name}.wav'; open(wav, 'wb').write(base64.b64decode(r['b64']))
        x, sr = sf.read(wav); sm = seam(x, sr, 240 / r['info']['bpm']); r['info']['seam'] = sm; r['info']['ms_total'] = r['ms']
        subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', wav, '-b:a', '192k', f'{OUT}/{name}.mp3'], check=True)
        sf.write(f'{OUT}/{name}_loop.wav', np.concatenate([x, x]), sr); subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', f'{OUT}/{name}_loop.wav', '-b:a', '160k', f'{OUT}/{name}_loop.mp3'], check=True); os.remove(f'{OUT}/{name}_loop.wav'); os.remove(wav)
        json.dump(dict(pr=pr, seed=seed, **r['info']), open(f'{OUT}/{name}.json', 'w'), ensure_ascii=False, indent=1); res[name] = dict(pr=pr, seed=seed, **r['info'])
        print(name, pr, seed, f"{r['info']['bpm']}bpm {r['info']['dur']:.0f}s lufs {r['info']['lufs']:.1f} gen {r['ms']/1000:.1f}s", {k2: round(v, 2) for k2, v in sm.items()}, flush=True)
    b.close()
json.dump(res, open(f'{OUT}/all.json', 'w'), ensure_ascii=False, indent=1)
