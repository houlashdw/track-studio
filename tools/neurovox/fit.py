#!/usr/bin/env python3
"""Подгонка TTS-слов под ноты + сведение. python3 fit.py words|dry|hook ..."""
import sys, os, json, numpy as np, soundfile as sf
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import nv
SR_OUT = 44100
LYR = {'en': [('light', 1), ('in', 1), ('the', 1), ('dark', 1), ('fire', 1), ('in', 1), ('my', 1), ('heart', 1)],
       'ru': [('свет', 1), ('в темноте', 3), ('огонь', 2), ('в груди', 2)]}
_C = {}
def chunk(lang, text, k, **kw):
    key = (lang, text, k, tuple(sorted(kw.items())))
    if key not in _C:
        x, sr, dt = nv.tts(lang, text, **kw); A = nv.trim(nv.analyze(x, sr)); A['sr'] = sr; _C[key] = (A, nv.split_syl(A, k), dt, len(x) / sr)
    return _C[key]
def syllables(lang, lyric=None, **kw):
    out = []
    for text, k in (lyric or LYR[lang]):
        A, sp, dt, dur = chunk(lang, text, k, **kw)
        for i, (a, b) in enumerate(sp): out.append({'A': A, 'a': a, 'b': b, 'word': text, 'i': i, 'k': k})
    return out
def sing_notes(lang, notes, lyric=None, **kw):
    """notes: [(t, d, midi)] (t отн. начала окна). Слог на ноту; короткие (<0.18 с) пропускаем, предыдущая тянется до следующей."""
    kept = [n for n in notes if n[1] >= .18]; S = syllables(lang, lyric, **kw); sylls = []; sr = S[0]['A']['sr']
    for i, n in enumerate(kept):
        nxt = kept[i + 1][0] if i + 1 < len(kept) else n[0] + n[1] + .3
        D = min(max(n[1], nxt - n[0] - .06), 1.15); s = dict(S[i % len(S)]); s.update(t0=n[0] + .12, D=D, m=n[2], m_prev=kept[i - 1][2] if i else n[2]); sylls.append(s)
    y = nv.render(sylls, sr); return y, sr, sylls
def window_notes(js, t0, t1):
    return [(x[0] - t0, x[1], x[2]) for x in js['vox'] if t0 <= x[0] < t1 and x[4] == 'sung']
def to44(y, sr):
    from scipy.signal import resample_poly
    from math import gcd
    g = gcd(SR_OUT, sr); return resample_poly(y, SR_OUT // g, sr // g).astype(np.float32)
def biquad_peak(x, sr, f, g_db, q=1.0):
    from scipy.signal import lfilter
    A = 10 ** (g_db / 40); w = 2 * np.pi * f / sr; al = np.sin(w) / (2 * q); b = [1 + al * A, -2 * np.cos(w), 1 - al * A]; a = [1 + al / A, -2 * np.cos(w), 1 - al / A]; return lfilter(np.array(b) / a[0], np.array(a) / a[0], x)
def vox_bus(v, sr, dist=.2):
    """та же идея, что у голосовой шины движка: ФВЧ 150, де-мутный срез, присутствие, мягкая параллельная дисторшн, короткая комната"""
    from scipy.signal import butter, sosfilt, fftconvolve
    v = sosfilt(butter(2, 150, 'hp', fs=sr, output='sos'), v); v = biquad_peak(v, sr, 300, -2.5, .8); v = biquad_peak(v, sr, 2800, 4, .9); v = biquad_peak(v, sr, 6500, 2, .7)
    d = np.tanh(v / (np.abs(v).max() + 1e-9) * 3) / 3 * np.abs(v).max(); v = (1 - dist) * v + dist * sosfilt(butter(2, 400, 'hp', fs=sr, output='sos'), d)
    rng = np.random.RandomState(1); n = int(.45 * sr); ir = rng.randn(n) * np.exp(-np.arange(n) / (.12 * sr)); ir[:int(.03 * sr)] = 0; ir /= np.abs(ir).sum()
    w = fftconvolve(v, ir)[:len(v)]; return (v + .22 * w).astype(np.float32)
def mix(music, voice, sr, lv_db=-2.0, duck=3.5):
    """music mono/стерео [N,(2)], voice моно; уровень голоса к RMS музыки по активным кадрам; провал музыки 1-4 кГц под голосом"""
    from scipy.signal import butter, sosfilt, sosfiltfilt
    if music.ndim == 1: music = np.stack([music, music], 1)
    n = min(len(music), len(voice)); music, voice = music[:n], voice[:n]
    env = np.abs(voice); env = sosfiltfilt(butter(2, 12, 'lp', fs=sr, output='sos'), env); env = np.clip(env / (env.max() * .25 + 1e-9), 0, 1)
    bp = butter(2, [1000, 4000], 'bp', fs=sr, output='sos'); mid = np.stack([sosfilt(bp, music[:, c]) for c in range(2)], 1); music = music - mid * (1 - 10 ** (-duck / 20)) * env[:, None]
    act = np.abs(voice) > np.abs(voice).max() * .05; rv = np.sqrt(np.mean(voice[act] ** 2)); rm = np.sqrt(np.mean(music ** 2))
    voice = voice * (rm * 10 ** (lv_db / 20) / rv); out = music + voice[:, None]; pk = np.abs(out).max(); return (out / pk * .89).astype(np.float32), voice
