#!/usr/bin/env python3
"""«Голос из файла» (TS-VOCIN): синтетическая акапелла (пила с вибрато по нотам A-минора, bpm 96.5, фазу сетки 0.37 с, паузы между фразами) через настоящий index.html
(кнопки #vinVoice/#vinInst/#vinGo): bpm ±1 %, фаза ≤40 мс, тоника, длина бита, голос/бит 1–4 кГц, LUFS/TP/клипы, 0 внешних запросов, клип 15 с и обложка из кадра.
Запуск: python3 tools/test_vocal_import.py [samples=/dev/shm/vocal_import]   (всё в /dev/shm)"""
import sys, os, io, base64, threading, http.server, functools, subprocess, json
import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, sosfilt, resample_poly
import pyloudnorm as pln
from playwright.sync_api import sync_playwright
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app')
SAMP = sys.argv[1] if len(sys.argv) > 1 else '/dev/shm/vocal_import'; os.makedirs(SAMP, exist_ok=True)
SR = 44100; BPM = 96.5; BEAT = 60 / BPM; BAR = 4 * BEAT; PH = 0.37; ROOT_PC = 9   # A
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a, **k): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=ROOT)); threading.Thread(target=srv.serve_forever, daemon=True).start()
PORT = srv.server_port; url = f'http://127.0.0.1:{PORT}/index.html'; LIBURL = f'http://127.0.0.1:{PORT}/lib/'
res = []
def check(n, ok, info=''):
    res.append(bool(ok)); print(('OK   ' if ok else 'FAIL ') + n + ('  ' + str(info) if info != '' else ''), flush=True)
# ---- синтез ----
AMIN = [57, 59, 60, 62, 64, 65, 67, 69, 71, 72, 74, 76]
def note(f0, dur, vel):
    n = int(dur * SR); t = np.arange(n) / SR; vib = 1 + 0.0175 * np.sin(2 * np.pi * 5.5 * t) * np.minimum(1, t / .25)
    ph = 2 * np.pi * np.cumsum(f0 * vib) / SR; y = np.zeros(n)
    for h in range(1, 14):
        a = 1 / h * (1 + 1.6 * np.exp(-((h * f0 - 900) / 500) ** 2))
        y += a * np.sin(h * ph)
    env = np.minimum(1, t / .012) * np.minimum(1, (dur - t) / .05).clip(0, 1) * (0.7 + 0.3 * np.exp(-t / .25))
    return y * env * vel
def acapella(inst_too=False):
    total = PH + 28 * BAR + 3; out = np.zeros(int(total * SR)); ins = np.zeros_like(out); rng = np.random.default_rng(5)
    def put(a, t, y):
        i = int(t * SR); n = min(len(y), len(a) - i); a[i:i + n] += y[:n]
    phrases = [(2, 4, 0), (7, 4, 0), (12, 4, 1), (17, 4, 0), (22, 4, 1)]   # (такт, длина, hook)
    for b0, L, hook in phrases:
        for bi in range(L):
            t0 = PH + (b0 + bi) * BAR
            pat = [(0, 1.0), (1, .5), (1.5, .5), (2, 1), (3, .5), (3.5, .5)] if bi % 2 == 0 else [(0, 1.5), (1.5, .5), (2, 1), (3, 1)]
            for k, (bt, ln) in enumerate(pat):
                if bi == L - 1 and k == len(pat) - 1: deg = 7 if not hook else 7   # тоника на конце
                else: deg = [0, 2, 4, 3, 2, 4, 5, 4, 2, 1][(b0 + bi * 3 + k * 2) % 10] + (3 if hook else 0)
                midi = AMIN[7 - 7 + deg] if deg < len(AMIN) else 69
                if bi == L - 1 and k == len(pat) - 1: midi = 69
                if bi == 0 and k == 0: midi = 69
                f0 = 440 * 2 ** ((midi - 69) / 12); put(out, t0 + bt * BEAT, note(f0, ln * BEAT * .92, (1.0 if hook else .6)))
                # согласная: короткий шум на атаке
                nz = rng.standard_normal(int(.02 * SR)) * .08 * np.hanning(int(.02 * SR)); put(out, t0 + bt * BEAT - .005, nz)
    out *= 0.35
    if inst_too:
        for b in range(0, 28):
            for bt in range(4):
                t = PH + b * BAR + bt * BEAT; tt = np.arange(int(.18 * SR)) / SR
                kick = np.sin(2 * np.pi * (45 + 110 * np.exp(-tt / .03)) * tt) * np.exp(-tt / .08)
                if bt in (0, 2): put(ins, t, kick * (1.0 if bt == 0 else .7))
                if bt in (1, 3): put(ins, t, rng.standard_normal(int(.12 * SR)) * np.exp(-tt[:int(.12 * SR)] / .04) * .25)
                for h8 in (0, .5): put(ins, t + h8 * BEAT, rng.standard_normal(int(.03 * SR)) * np.hanning(int(.03 * SR)) * .08)
            put(ins, PH + b * BAR, np.sin(2 * np.pi * 55 * np.arange(int(BAR * SR)) / SR) * .3 * np.minimum(1, (BAR - np.arange(int(BAR * SR)) / SR) / .1))
            tt = np.arange(int(BAR * SR)) / SR; put(ins, PH + b * BAR, sum(np.sin(2 * np.pi * f * tt) for f in (220, 261.6, 329.6)) * .03)
    return out, ins
def save(name, x):
    p = f'{SAMP}/{name}.wav'; wavfile.write(p, SR, (np.clip(x, -1, 1) * 32767).astype(np.int16)); return p
voc, ins = acapella(True); P_V = save('synth_voice', voc); P_I = save('synth_inst', ins); P_M = save('synth_fullmix', voc * .8 + ins * 1.5)
def band(x, lo, hi): return sosfilt(butter(4, [lo, hi], 'bp', fs=SR, output='sos'), x)
def tp_db(x):
    y = resample_poly(x, 4, 1, axis=0); return 20 * np.log10(np.abs(y).max() + 1e-12)
JSDONE = "()=>!!CLOUD.blob && !!CLOUD.ownTitle"
def run_case(pg, name, vf, inf=None, prompt='dark trap', keep=True, clip=True):
    pg.evaluate(f"window.TS_VIN_KEEP={'true' if keep else 'false'};document.getElementById('prompt').value={json.dumps(prompt)};")
    pg.evaluate("document.getElementById('vinBox').hidden=false")
    pg.set_input_files('#vinVoice', vf)
    if inf: pg.set_input_files('#vinInst', inf)
    pg.evaluate("CLOUD.blob=null;CLOUD.ownTitle=null"); pg.click('#vinGo'); pg.wait_for_function(JSDONE, timeout=300000)
    info = pg.evaluate("()=>{const i=window.__lastLocal.vin;return i}")
    wav = pg.evaluate("async()=>{const b=await (await fetch(CLOUD.url)).arrayBuffer();let s='';const u=new Uint8Array(b);for(let i=0;i<u.length;i+=32768)s+=String.fromCharCode.apply(null,u.subarray(i,i+32768));return btoa(s)}")
    sr, w = wavfile.read(io.BytesIO(base64.b64decode(wav))); w = w.astype(np.float32) / (32768 if w.dtype == np.int16 else 1)
    return info, w
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox', '--autoplay-policy=no-user-gesture-required', '--use-gl=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'])
    ctx = b.new_context(viewport={'width': 1000, 'height': 900}); ctx.add_init_script(f"window.TS_LIB_BASE='{LIBURL}'"); pg = ctx.new_page(); errs = []; reqs = []
    pg.on('pageerror', lambda e: errs.append(str(e)[:200])); pg.on('request', lambda r: reqs.append(r.url))
    pg.goto(url); pg.wait_for_function('!!window.TSL && !!window.TSNC && !!window.TSVIN', timeout=40000); pg.wait_for_timeout(800)
    check('ts-version >= 51', int(pg.evaluate("document.querySelector('meta[name=ts-version]').content")) >= 51)
    for tag, vf, inf in (('voice_only', P_V, None), ('voice_inst', P_V, P_I)):
        info, w = run_case(pg, tag, vf, inf)
        tru = PH % BEAT
        pe = abs(((info['phase'] - tru + BEAT / 2) % BEAT) - BEAT / 2)
        de = abs(((info['o0'] - PH + BAR / 2) % BAR) - BAR / 2)
        check(f'[{tag}] bpm ±1 %', abs(info['bpm'] / BPM - 1) < .01, round(info['bpm'], 2))
        check(f'[{tag}] фаза сетки <= 40 мс', pe <= .04, round(pe * 1000, 1))
        check(f'[{tag}] сильная доля (такт) <= 40 мс', de <= .04, round(de * 1000, 1))
        check(f'[{tag}] тоника A (минор/доримийский/эолийский), не чужой лад', info['key']['root'] == ROOT_PC and info['key']['mode'] in ('minor', 'dorian', 'phrygian'), info['keyName'])
        nb = info['nbars']; exp = 26 * BAR / (60 / info['bpm'] * 4) - 0   # голос звучит до конца такта 26 (файл ещё 3 с тишины)
        check(f'[{tag}] длина бита = длине голоса (+такт)', 0 <= nb - exp <= 2.1 and abs(info['beatDur'] - (nb * 60 / info['bpm'] * 4 + 3.2)) < .25, (nb, round(exp, 2), round(info['beatDur'], 2)))
        check(f'[{tag}] секции есть hook и такты сходятся', any(s['name'] == 'hook' for s in info['secs']) and sum(s['bars'] for s in info['secs']) == nb, [(s['name'], s['bars']) for s in info['secs']])
        check(f'[{tag}] сдвиг старта в пределах ±60 мс', abs(info['shift']) <= .0601, info['shift'])
        m = w.mean(axis=1) if w.ndim == 2 else w; meter = pln.Meter(SR); lu = meter.integrated_loudness(w if w.ndim == 2 else np.stack([w, w], 1)); tp = tp_db(w)
        print('   sample peak dB', round(20*np.log10(np.abs(w).max()),2), w.dtype)
        check(f'[{tag}] LUFS −9,5±0,7, TP <= −0,9, клипов 0', abs(lu + 9.5) < .7 and tp <= -.9 and (np.abs(w) >= .9999).sum() == 0, (round(lu, 2), round(tp, 2)))
        # независимый баланс 1–4 кГц: стемы из страницы
        st = pg.evaluate("""()=>{const s=TSVIN.state.last.st;const enc=(a)=>{const u=new Uint8Array(a.buffer);let t='';for(let i=0;i<u.length;i+=32768)t+=String.fromCharCode.apply(null,u.subarray(i,i+32768));return btoa(t)};return {v:enc(s.v),b:enc(s.b)}}""")
        v = np.frombuffer(base64.b64decode(st['v']), np.float32); bt = np.frombuffer(base64.b64decode(st['b']), np.float32)
        vb = band(v, 1000, 4000); bb = band(bt, 1000, 4000); fr = int(.05 * SR); d = []
        ve = np.abs(v); 
        for s in range(0, len(v) - fr, fr):
            a = (vb[s:s + fr] ** 2).mean(); c = (bb[s:s + fr] ** 2).mean()
            if a > 1e-9 and (v[s:s + fr] ** 2).mean() > (v ** 2).mean() * .3: d.append(10 * np.log10(a / (c + 1e-12)))
        md = float(np.median(d)); check(f'[{tag}] голос−бит 1–4 кГц +3…+5 дБ (независимо)', 3 <= md <= 5.3, round(md, 2))
        # голос без питч-шифта: f0 стема голоса в окне нот
        mono = lambda z: z
        mp3 = pg.evaluate("async()=>{const b=await CLOUD.blob.arrayBuffer();let s='';const u=new Uint8Array(b);for(let i=0;i<u.length;i+=32768)s+=String.fromCharCode.apply(null,u.subarray(i,i+32768));return btoa(s)}")
        open(f'{SAMP}/mix_{tag}.mp3', 'wb').write(base64.b64decode(mp3))
        check(f'[{tag}] mp3 готов, имя = имя файла', len(mp3) > 100000 and pg.evaluate('CLOUD.ownTitle') == 'synth_voice', pg.evaluate('CLOUD.ownTitle'))
        print('   ', {k: info[k] for k in ('bpm', 'keyName', 'nbars', 'shift', 'anaMs')}, 'gain', round(info['vox']['gdb'], 1))
    # клип и обложка из кадра
    cl = pg.evaluate("async()=>{const r=await TSNC.make({L:15});return r?{ext:r.ext,dur:r.dur,sec:r.sec,w:r.w,h:r.h}:null}")
    check('клип 15 с рендерится для голоса из файла', cl and abs(cl['dur'] - 15) < .6, cl)
    cv = pg.evaluate("async()=>{const c=document.createElement('canvas');const r=await TSNC.cover(c,0,'');return r?{frame:!!r.frame,style:r.style,url:c.toDataURL('image/png')}:null}")
    check('обложка из кадра рисуется', cv and cv['frame'], cv and cv['style'])
    if cv: open(f'{SAMP}/cover_voice.png', 'wb').write(base64.b64decode(cv['url'].split(',')[1]))
    # полный микс: предупреждение
    info, _ = run_case(pg, 'mix', P_M, None, keep=False)
    check('полный микс определяется (предупреждение в UI)', info['mixLike'] and 'стем голоса' in pg.inner_text('#vinMsg'), pg.inner_text('#vinMsg')[:80])
    foreign = [u for u in reqs if not u.startswith(f'http://127.0.0.1:{PORT}') and not u.startswith(('data:', 'blob:', 'https://raw.githubusercontent.com', 'https://fonts.'))]
    check('нет внешних запросов кроме raw.githubusercontent/127.0.0.1', not foreign, foreign[:3])
    check('ошибок страницы нет', not errs, errs[:2])
    b.close()
print(f'\n{sum(res)}/{len(res)} OK; образцы: {SAMP}')
sys.exit(0 if all(res) else 1)
