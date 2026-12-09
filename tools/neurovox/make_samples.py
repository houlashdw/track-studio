#!/usr/bin/env python3
"""Образцы + замеры: сухой голос 8 с (en, ru) и хук 20 с поверх треков движка. Вход: /tmp/nv/<имя>.json + _music.wav (export_track.py)."""
import sys, os, json, numpy as np, soundfile as sf, subprocess
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import nv, fit, asr_meter as AM
OUT = sys.argv[1] if len(sys.argv) > 1 else '/home/claude/out_neuro'; IN = '/tmp/nv'; os.makedirs(OUT, exist_ok=True)
def mp3(wav, path): subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', wav, '-b:a', '192k', path])
def pitch_err(y, sr, sylls):
    f, v = nv.f0_track(y, sr); hop = 512; errs = []
    for s in sylls:
        if s['D'] < .3: continue
        a = int((s['t0'] + .1) / hop * sr); b = int((s['t0'] + s['D'] * .8) / hop * sr); ff = f[a:b]; vv = v[a:b]; ff = ff[vv & ~np.isnan(ff)] if len(ff) else ff
        if len(ff) >= 4: errs.append(1200 * np.log2(np.median(ff) / nv.midi_hz(s['m'])))
    e = np.abs(errs); return (float(np.median(e)), float(np.percentile(e, 90)), len(e)) if len(e) else (None, None, 0)
def hnr_notes(y, sr, sylls):
    h = []
    for s in sylls:
        if s['D'] < .3: continue
        a = int((s['t0'] + .15) * sr); seg = y[a:a + int(.2 * sr)]; r = nv.hnr(seg, sr, nv.midi_hz(s['m']))
        if r is not None: h.append(r)
    return float(np.median(h)) if h else None
rows = {}
for tag, (lang, trk, off) in {'en_phonk': ('en', 'phonk', 0), 'ru_cine': ('ru', 'cine', 0), 'en_cine': ('en', 'cine', 0), 'ru_phonk': ('ru', 'phonk', 0)}.items():
    js = json.load(open(f'{IN}/{trk}.json')); hooks = [s for s in js['sections'] if s['name'] == 'hook']; h = hooks[0]
    # сухой 8 с: начало первого хука
    nt = fit.window_notes(js, h['t0'], h['t0'] + 8); y, sr, sy = fit.sing_notes(lang, nt); y8 = y[:int(8 * sr)]
    pe = pitch_err(y, sr, sy); hn = hnr_notes(y, sr, sy)
    sf.write(f'{OUT}/dry_{tag}.wav', fit.to44(y8, sr) / (np.abs(y8).max() + 1e-9) * .8, 44100); mp3(f'{OUT}/dry_{tag}.wav', f'{OUT}/dry_{tag}.mp3'); os.remove(f'{OUT}/dry_{tag}.wav')
    # ASR свободно: ожидаемый текст = слоги по порядку
    exp = ' '.join(s['word'] if s['i'] == 0 else '' for s in sy[:len(sy)]).split(); hyp = AM.transcribe(y8, sr, lang)
    ref = ' '.join(exp[:12]); rows[tag] = dict(pitch_med=pe[0], pitch_p90=pe[1], n=pe[2], hnr=hn, asr=hyp, ref=ref, wer=AM.wer(ref, hyp, lang))
    print(tag, rows[tag], flush=True)
    # хук 20 с над треком (второй хук, если ≥20 с, иначе первый)
    hk = max(hooks, key=lambda s: s['t1'] - s['t0']); t0 = hk['t0']; mus, msr = sf.read(f'{IN}/{trk}_music.wav'); mus = mus[int(t0 * msr):int((t0 + 20) * msr)]
    nt = fit.window_notes(js, t0, t0 + 20); y, sr, sy = fit.sing_notes(lang, nt); v = fit.to44(y, sr); v = np.pad(v, (0, max(0, len(mus) - len(v))))[:len(mus)]
    v = fit.vox_bus(v, 44100); out, vv = fit.mix(mus, v, 44100); sf.write(f'{OUT}/_t.wav', out, 44100); mp3(f'{OUT}/_t.wav', f'{OUT}/hook_{tag}.mp3'); os.remove(f'{OUT}/_t.wav')
json.dump(rows, open(f'{OUT}/measures.json', 'w'), ensure_ascii=False, indent=1)
