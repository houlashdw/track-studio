#!/usr/bin/env python3
"""Проверка локального режима без телефона: рендерит треки в headless Chromium (настоящий app/index.html), считает метрики.
Запуск: python3 tools/test_local.py [папка_вывода]   (нужны playwright, numpy, soundfile, ffmpeg; Chrome — /usr/bin/google-chrome или CHROME=...)"""
import sys, os, json, base64, re, subprocess, threading, http.server, functools
import numpy as np, soundfile as sf
from playwright.sync_api import sync_playwright
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app')
OUT = sys.argv[1] if len(sys.argv) > 1 else '/tmp/local_out'; os.makedirs(OUT, exist_ok=True)
RUNS = [('', 101, 'seed101'), ('', 102, 'seed102'), ('', 103, 'seed103'), ('dark bell trap 808 slow', 201, 'p_dark_bell'), ('мягкий пианино lofi', 202, 'p_soft_piano')]
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a, **k): pass
H = functools.partial(Q, directory=ROOT)
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
url = f'http://127.0.0.1:{srv.server_port}/index.html'
JS = """async([pr,seed])=>{const r=await TSL.generate(pr,{seed});const b=TSL.wavBlob(r.L,r.R),u=new Uint8Array(await b.arrayBuffer());let s='';for(let i=0;i<u.length;i+=32768)s+=String.fromCharCode.apply(null,u.subarray(i,i+32768));return{info:r.info,b64:btoa(s)}}"""
res = {}
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox'])
    pg = b.new_page(); pg.on('pageerror', lambda e: print('PAGE ERROR', str(e)[:200])); pg.goto(url); pg.wait_for_function('window.TSL', timeout=20000)
    for pr, seed, name in RUNS:
        r = pg.evaluate(JS, [pr, seed]); open(f'{OUT}/{name}.wav', 'wb').write(base64.b64decode(r['b64'])); res[name] = r['info']
    b.close()
def ff_loud(path):
    t = subprocess.run(['ffmpeg', '-nostats', '-i', path, '-af', 'ebur128=peak=true', '-f', 'null', '-'], capture_output=True, text=True).stderr
    return float(re.findall(r'I:\s+(-?[\d.]+) LUFS', t)[-1]), float(re.findall(r'Peak:\s+(-?[\d.]+) dBFS', t)[-1])
def finger(m, sr):   # хрома + средние лог-спектр + онсет-огибающая
    n = 4096; fr = np.fft.rfftfreq(n, 1 / sr); ch = np.zeros(12); lm = np.zeros(24); env = []
    for i in range(0, len(m) - n, n // 2):
        S = np.abs(np.fft.rfft(m[i:i + n] * np.hanning(n))); env.append(S[(fr > 2000)].sum())
        k = (fr > 80) & (fr < 2000); ch += np.bincount((np.round(12 * np.log2(fr[k] / 261.63)) % 12).astype(int), weights=S[k], minlength=12)
        e = np.logspace(1.3, 4.3, 25); lm += np.array([S[(fr >= e[j]) & (fr < e[j + 1])].sum() for j in range(24)])
    env = np.diff(np.array(env)); env[env < 0] = 0; return ch / ch.sum(), np.log(lm / lm.sum() + 1e-9), env
ok = True; fps = {}
for pr, seed, name in RUNS:
    path = f'{OUT}/{name}.wav'; x, sr = sf.read(path); m = x.mean(1); I, tp = ff_loud(path); inf = res[name]
    pk = 20 * np.log10(np.abs(x).max()); clip = int((np.abs(x) >= .999).sum()); sil = np.abs(x).max() < 1e-3
    secs = []
    for s in inf['secs']:
        seg = x[int(s['t0'] * sr):int(s['t1'] * sr)]; sf.write(f'{OUT}/_seg.wav', seg, sr); secs.append((s['name'], ff_loud(f'{OUT}/_seg.wav')[0]))
    hook = np.mean([l for n, l in secs if n == 'hook']); low = np.mean([l for n, l in secs if n in ('intro', 'verse', 'break', 'outro')])
    good = (not sil) and clip == 0 and tp <= -0.5 and -12.5 <= I <= -8.5 and 55 <= len(x) / sr <= 150 and hook > low
    ok &= good; fps[name] = finger(m, sr)
    print(('OK  ' if good else 'FAIL'), name, '| сид', inf['seed'], inf['bpm'], 'bpm', inf['key'], inf['genre'], inf['lead'] + '+' + inf['counter'], 'кит', inf['kit'])
    print(f'     длит {len(x)/sr:.1f} с, пик {pk:.2f} dBFS, истинный пик {tp:.1f}, LUFS {I:.1f}, клипов {clip}, сборка {inf["ms"]/1000:.1f} с | секции LUFS: ' + ' '.join(f'{n} {l:.1f}' for n, l in secs))
names = list(fps)
print('\nразличия между треками (меньше = похожи; хрома-расстояние / спектр / корреляция онсетов):')
for i in range(len(names)):
    for j in range(i + 1, len(names)):
        a, c = fps[names[i]], fps[names[j]]; n = min(len(a[2]), len(c[2])); cor = np.corrcoef(a[2][:n], c[2][:n])[0, 1]
        dch = np.abs(a[0] - c[0]).sum(); dsp = np.abs(a[1] - c[1]).mean(); print(f'  {names[i]:13s} {names[j]:13s} хрома {dch:.2f} спектр {dsp:.2f} онсеты {cor:.2f}')
        if cor > .6 and dch < .2: print('  ^ слишком похожи'); ok = False
print('\nИТОГ:', 'всё в норме' if ok else 'есть замечания'); os.remove(f'{OUT}/_seg.wav'); sys.exit(0 if ok else 1)
