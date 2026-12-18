#!/usr/bin/env python3
"""TS-VOCIN: попадание голоса в сетку нашего бита при заданных стемах (голос + минус). Всё считается по аудио/событиям НЕЗАВИСИМО от анализа приложения.
python3 tools/test_vocal_beat.py VOCALS.mp3 MINUS.mp3 OUT_DIR [--app ПУТЬ_К_app] [--prompt rage] [--tag t] [--no-inst]
Метрики: атаки голоса (librosa по стему) в ±40 мс от 1/16 нашего бита (+ случайный базис = средняя по случайным фазам сетки, R Рэлея);
ошибка долей нашего бита против долей минуса (librosa.beat_track, независимо от приложения): медиана/p90 мс и дрейф мс/мин; LUFS/TP/клипы; голос−бит 1–4 кГц.
Аудио/тексты в репо не кладём (всё в OUT_DIR, /dev/shm)."""
import sys, os, io, json, base64, threading, http.server, functools, argparse
import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, sosfilt, resample_poly
import pyloudnorm as pln, librosa
from playwright.sync_api import sync_playwright
ap = argparse.ArgumentParser(); ap.add_argument('voc'); ap.add_argument('minus'); ap.add_argument('out')
ap.add_argument('--app', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app')); ap.add_argument('--prompt', default='rage'); ap.add_argument('--tag', default='t'); ap.add_argument('--no-inst', action='store_true')
a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *x, **k): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=os.path.abspath(a.app))); threading.Thread(target=srv.serve_forever, daemon=True).start()
PORT = srv.server_port; url = f'http://127.0.0.1:{PORT}/index.html'; LIBURL = f'http://127.0.0.1:{PORT}/lib/'
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox', '--autoplay-policy=no-user-gesture-required', '--use-gl=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'])
    ctx = b.new_context(viewport={'width': 1000, 'height': 900}); ctx.add_init_script(f"window.TS_LIB_BASE='{LIBURL}'"); pg = ctx.new_page(); errs = []; reqs = []
    pg.on('pageerror', lambda e: errs.append(str(e)[:200])); pg.on('request', lambda r: reqs.append(r.url))
    pg.goto(url); pg.wait_for_function('!!window.TSL && !!window.TSVIN', timeout=40000); pg.wait_for_timeout(800)
    pg.evaluate(f"window.TS_VIN_KEEP=true;document.getElementById('prompt').value={json.dumps(a.prompt)};document.getElementById('vinBox').hidden=false")
    pg.set_input_files('#vinVoice', a.voc)
    if not a.no_inst: pg.set_input_files('#vinInst', a.minus)
    pg.evaluate("CLOUD.blob=null;CLOUD.ownTitle=null"); pg.click('#vinGo'); pg.wait_for_function("()=>!!CLOUD.blob && !!CLOUD.ownTitle", timeout=900000)
    info = pg.evaluate("()=>window.__lastLocal"); ev = pg.evaluate("()=>{const e=TSL.lastEvents;return {bpm:e.bpm,dur:e.dur,kick:e.kick,snare:e.snare,hat:e.hat,sections:e.sections}}")
    wav = pg.evaluate("async()=>{const b=await (await fetch(CLOUD.url)).arrayBuffer();let s='';const u=new Uint8Array(b);for(let i=0;i<u.length;i+=32768)s+=String.fromCharCode.apply(null,u.subarray(i,i+32768));return btoa(s)}")
    mp3 = pg.evaluate("async()=>{const b=await CLOUD.blob.arrayBuffer();let s='';const u=new Uint8Array(b);for(let i=0;i<u.length;i+=32768)s+=String.fromCharCode.apply(null,u.subarray(i,i+32768));return btoa(s)}")
    st = pg.evaluate("""()=>{const s=TSVIN.state.last.st;const enc=(a)=>{const u=new Uint8Array(a.buffer);let t='';for(let i=0;i<u.length;i+=32768)t+=String.fromCharCode.apply(null,u.subarray(i,i+32768));return btoa(t)};return {v:enc(s.v),b:enc(s.b)}}""")
    b.close()
open(f'{a.out}/{a.tag}.mp3', 'wb').write(base64.b64decode(mp3)); json.dump({'vin': info['vin'], 'bpm': ev['bpm']}, open(f'{a.out}/{a.tag}_info.json', 'w'), default=str)
SR = 44100; sr, w = wavfile.read(io.BytesIO(base64.b64decode(wav))); w = w.astype(np.float32) / 32768
vin = info['vin']; dly = vin['vox']['dly']; bpm = ev['bpm']; beat = 60 / bpm; step = beat / 4
# сетка нашего бита (по событиям, время бита)
pts = np.array([t for k in ('kick', 'snare', 'hat') for t, *_ in ev[k]])
def fold(pts, per): z = np.exp(2j * np.pi * pts / per).mean(); return np.angle(z) / (2 * np.pi) * per, abs(z)
ph_s, Rg = fold(pts, step); ph_b, _ = fold(np.array([t for t, *_ in ev['kick']]), beat)
ph_b = 0.0   # бит начинается с такта 0 (проверяем: фаза сетки 1/16 по событиям ≈ 0)
ph_chk = float(((ph_s + step / 2) % step) - step / 2)
# атаки голоса
SRA = 22050; H = 128; m, _ = librosa.load(f'{a.minus}', sr=SRA)
vv = np.frombuffer(base64.b64decode(st['v']), np.float32); v = librosa.resample(vv, orig_sr=SR, target_sr=SRA)   # стем голоса ПОСЛЕ обработки (с выравниванием), уже во времени бита
von = librosa.onset.onset_detect(y=v, sr=SRA, hop_length=H, units='time')
def hit(on, per, ph, tol=.04): d = ((on - ph + per / 2) % per) - per / 2; return float((abs(d) < tol).mean()), float(np.median(abs(d)) * 1000)
h, med = hit(von, step, ph_s); rb = float(np.mean([hit(von, step, ph_s + q)[0] for q in np.linspace(0, step, 40, endpoint=False)]))
Rv = abs(np.exp(2j * np.pi * (von - ph_s) / step).mean()); Rrand = 1 / np.sqrt(len(von))
# доли минуса против долей нашего бита
em = librosa.onset.onset_strength(y=m, sr=SRA, hop_length=H)
t_, bt = librosa.beat.beat_track(onset_envelope=em, sr=SRA, hop_length=H, start_bpm=bpm, tightness=300); bt = librosa.frames_to_time(bt, sr=SRA, hop_length=H) + dly
d = ((bt - ph_b + beat / 2) % beat) - beat / 2; k = np.arange(len(d)); sl = np.polyfit(bt, d, 1)[0] * 60 * 1000 if len(d) > 4 else 0
# при оптимальном разнесении (минус может идти на половине/двойном темпе): берём кратность 1, 2, 1/2 с минимальной ошибкой
best = None
for mult in (1,):
    per = beat * mult; dd = ((bt - ph_b + per / 2) % per) - per / 2; e = (float(np.median(abs(dd)) * 1000), float(np.percentile(abs(dd), 90) * 1000), mult)
    if best is None or e[0] < best[0]: best = e
# уровень/громкость
Wm = w if w.ndim == 2 else np.stack([w, w], 1); lu = pln.Meter(SR).integrated_loudness(Wm); tp = 20 * np.log10(np.abs(resample_poly(Wm, 4, 1, axis=0)).max() + 1e-12); clips = int((np.abs(Wm) >= .9999).sum())
vv = np.frombuffer(base64.b64decode(st['v']), np.float32); bb = np.frombuffer(base64.b64decode(st['b']), np.float32); bp = lambda x: sosfilt(butter(4, [1000, 4000], 'bp', fs=SR, output='sos'), x)
vb, bbb = bp(vv), bp(bb); fr = int(.05 * SR); dd2 = [10 * np.log10((vb[s:s + fr] ** 2).mean() / ((bbb[s:s + fr] ** 2).mean() + 1e-12)) for s in range(0, len(vv) - fr, fr) if (vv[s:s + fr] ** 2).mean() > (vv ** 2).mean() * .3 and (vb[s:s + fr] ** 2).mean() > 1e-9]
R = {'tag': a.tag, 'bpm_beat': round(bpm, 3), 'bpm_vin': round(vin['bpm'], 3), 'key': vin['keyName'], 'nbars': vin['nbars'], 'n_voice_onsets': int(len(von)), 'grid_R_events': round(float(Rg), 3), 'grid_phase_ms': round(ph_chk * 1000, 1),
     'voice_hit40': round(h, 3), 'voice_hit40_random': round(rb, 3), 'voice_med_dev_ms': round(med, 1), 'voice_R': round(float(Rv), 3), 'voice_R_random': round(float(Rrand), 3),
     'minus_beats': int(len(bt)), 'beatgrid_err_med_ms': round(best[0], 1), 'beatgrid_err_p90_ms': round(best[1], 1), 'beatgrid_mult': best[2], 'beatgrid_drift_ms_per_min': round(float(sl), 1),
     'LUFS': round(float(lu), 2), 'TP': round(float(tp), 2), 'clips': clips, 'vox_minus_beat_1_4k': round(float(np.median(dd2)), 2), 'errs': errs[:2], 'ext': [u for u in reqs if not u.startswith((f'http://127.0.0.1:{PORT}', 'data:', 'blob:', 'https://raw.githubusercontent.com', 'https://fonts.'))][:3],
     'grid': vin.get('grid')}
json.dump(R, open(f'{a.out}/{a.tag}_metrics.json', 'w'), indent=1); print(json.dumps(R, ensure_ascii=False))
