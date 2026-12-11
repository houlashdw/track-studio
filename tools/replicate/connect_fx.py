#!/usr/bin/env python3
"""«Коннект к биту»: эффекты на стыках секций в бите и голосе. Вход: <dir> с beat.wav, vox_dry.wav, beat_info.json (fit_beat.py).
Выход: beat_fx.wav (тейп-стоп), voxfx.wav (стерео), fx.json. На хуке не больше 2 эффектов одновременно: октавный дубль + (броски — только в python-версии).
python3 tools/replicate/connect_fx.py <dir> [--throws]"""
import sys, os, json, argparse, subprocess
import numpy as np, soundfile as sf, librosa
from scipy.signal import butter, sosfilt, fftconvolve

def phrases(x, sr, gap=.25):
    e = librosa.feature.rms(y=x, hop_length=512)[0]; t = librosa.times_like(e, sr=sr, hop_length=512); act = e > np.percentile(e, 95) * .06
    d = np.diff(act.astype(int)); st = list(t[1:][d == 1]); en = list(t[1:][d == -1]); P = []
    if act[0]: st.insert(0, 0.0)
    if len(st) > len(en): en.append(t[-1])
    for a, b in zip(st, en):
        if P and a - P[-1][1] < gap: P[-1][1] = b
        else: P.append([a, b])
    return P

def lp(x, sr, f): return sosfilt(butter(2, f, 'low', fs=sr, output='sos'), x)
def hp(x, sr, f): return sosfilt(butter(2, f, 'high', fs=sr, output='sos'), x)

def tape_stop(x, a, b):
    """x[a:b] читаем с замедляющейся скоростью до остановки; длина окна сохраняется, тишина к концу"""
    n = b - a; seg = x[a:b]; t = np.linspace(0, 1, n); sp = (1 - t) ** 1.4; pos = np.cumsum(sp); pos = pos / pos[-1] * (n - 1) * .62
    idx = np.interp(pos, np.arange(n), np.arange(n)); 
    out = np.stack([np.interp(idx, np.arange(n), seg[:, c]) for c in range(seg.shape[1])], 1) * (1 - .93 * t ** 3)[:, None]
    x[a:b] = out

def onset_in(arr, i0, sr, ms=1.5):
    """короткий вход (1.5 мс) на первом отсчёте хука после тейп-стопа: убирает ступеньку тишина -> удар"""
    m = int(ms / 1000 * sr); arr[i0:i0 + m] *= np.linspace(0, 1, m)[:, None]

def pitch(x, sr, semis, tmp):
    sf.write(tmp + '_a.wav', x, sr, subtype='PCM_24'); subprocess.run(['rubberband', '-q', '-p', '%.2f' % semis, tmp + '_a.wav', tmp + '_b.wav'], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    y, _ = sf.read(tmp + '_b.wav'); y = y[:, 0] if y.ndim > 1 else y; return np.pad(y, (0, max(0, len(x) - len(y))))[:len(x)]

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('dir'); ap.add_argument('--throws', action='store_true'); a = ap.parse_args(); D = a.dir
    info = json.load(open(D + '/beat_info.json')); bpm = float(info['bpm']); bar = 240 / bpm; S = info['sections']
    v, sr = sf.read(D + '/vox_dry.wav'); v = v if v.ndim == 1 else v.mean(1); b, sb = sf.read(D + '/beat.wav', always_2d=True); assert sr == sb
    n = max(len(v), len(b)); v = np.pad(v, (0, n - len(v))); b = np.pad(b, ((0, n - len(b)), (0, 0)))
    P = phrases(v, sr); hooks = [q for q in S if q['name'] == 'hook']; verses = [q for q in S if q['name'] == 'verse']
    V = np.stack([v, v], 1); L = np.zeros_like(V); log = []; rng = np.random.RandomState(7); lvl = lambda db: 10 ** (db / 20)
    # импульс комнаты для свелла
    ir = rng.randn(int(1.4 * sr)) * np.exp(-np.arange(int(1.4 * sr)) / (.38 * sr)); ir = lp(ir, sr, 5000); ir /= np.abs(ir).sum() ** .5
    for h in hooks:
        t0 = h['t0']; i0 = int(t0 * sr); ts = int((t0 - bar / 8) * sr); prev = [p for p in P if p[1] <= t0 - .02]
        # 1) обратный ревер-свелл голоса: за 1 такт до хука, последняя фраза через ревер -> разворот, конец у начала тейп-стопа
        if prev:
            pe = prev[-1][1]; seg = v[int(max(prev[-1][0], pe - 1.1) * sr):int(pe * sr)]; wet = fftconvolve(seg, ir)[:int(bar * sr)]; wet = lp(wet, sr, 6500)[::-1].copy()
            wet = wet[-int(bar * sr):]; fa = np.hanning(2 * len(wet))[:len(wet)]; wet = wet * fa; wet = wet / (np.abs(wet).max() + 1e-9) * .18
            e = ts; s0 = e - len(wet)
            if s0 > 0: L[s0:e, 0] += wet; L[s0:e, 1] += wet[::-1] * .8 + wet * .2; log.append(('swell', round(s0 / sr, 2), round(e / sr, 2)))
        # 2) заикание последнего слога: окно bar/4..bar/8 до хука = повтор последней 1/16 звучащего перед ним
        g = int(bar / 16 * sr); w0 = int((t0 - bar / 4) * sr); w1 = ts
        if prev and prev[-1][1] > t0 - bar / 2:
            gr = v[w0 - g:w0].copy() if w0 - g > 0 else None
            if gr is not None and np.abs(gr).max() > 1e-3:
                for k in range((w1 - w0) // g + 1):
                    o = w0 + k * g; m = min(g, w1 - o)
                    if m > 0: V[o:o + m, :] = (gr[:m] * np.hanning(m * 2)[m:][::-1] ** .3 * lvl(-1.5 * k))[:, None]
                log.append(('stutter', round(w0 / sr, 2), round(w1 / sr, 2)))
        # 3) тейп-стоп последней 1/8 такта: бит и голос (вместе)
        for arr in (b, V, L): tape_stop(arr, ts, i0)
        for arr in (b, V, L): onset_in(arr, i0, sr)
        log.append(('tapestop', round(ts / sr, 2), round(t0, 2)))
    # октавный дубль хука -12 дБ: октавой ниже, широкий (Haas 16 мс + пан)
    for h in hooks:
        a0, a1 = int(h['t0'] * sr), int(h['t1'] * sr); seg = v[a0:a1]
        if np.abs(seg).max() < 1e-3: continue
        d = pitch(seg, sr, -12, D + '/_oc') * lvl(-12); d = hp(d, sr, 120); f = np.hanning(int(.05 * sr) * 2); n_ = len(f) // 2
        d[:n_] *= f[:n_]; d[-n_:] *= f[n_:]; dl = int(.016 * sr); R_ = np.concatenate([np.zeros(dl), d[:-dl]])
        L[a0:a1, 0] += d * .9; L[a0:a1, 1] += R_ * .9; log.append(('octdub', round(h['t0'], 2), round(h['t1'], 2)))
    # ад-либы: повтор последнего слога строк куплета (-10 дБ, дилей 1/8, 2 повтора, ФНЧ)
    dl8 = int(60 / bpm / 2 * sr); na = 0
    for q in verses:
        for p in P:
            if q['t0'] < p[1] <= q['t1'] - .3:
                nxt = [r for r in P if r[0] > p[1]]
                if nxt and nxt[0][0] - p[1] < .35: continue
                e = int(p[1] * sr); sl = int(.22 * sr); seg = lp(v[e - sl:e], sr, 4500) * np.hanning(sl * 2)[sl:] ** .2 * lvl(-10)
                for r in (1, 2):
                    o = e + r * dl8
                    if o + sl < n: ch = r % 2; L[o:o + sl, ch] += seg * lvl(-4 * (r - 1)); na += 1
    log.append(('adlib', na))
    if a.throws:   # python-версия: эхо-броски концов фраз на 3/16
        dl = int(60 / bpm * .75 * sr); nt = 0
        for p in P:
            nxt = [r for r in P if r[0] > p[1]]
            if nxt and nxt[0][0] - p[1] < .3: continue
            e = int(p[1] * sr); sl = int(.35 * sr); seg = lp(v[e - sl:e], sr, 3200) * np.hanning(sl * 2)[sl:]
            for r in (1, 2, 3):
                o = e + r * dl
                if o + sl < n: L[o:o + sl, r % 2] += seg * .4 * (.55 ** (r - 1)); nt += 1
        log.append(('throws', nt))
    out = V + L; out /= max(1.0, np.abs(out).max() / .95)
    sf.write(D + '/voxfx.wav', out.astype(np.float32), sr, subtype='PCM_24'); sf.write(D + '/beat_fx.wav', b.astype(np.float32), sr, subtype='PCM_24')
    json.dump(log, open(D + '/fx.json', 'w')); print(log)

if __name__ == '__main__': main()
