"""Аудио-утилиты (numpy/scipy/ffmpeg): метрики качества, обрезка тишины, нормализация, ogg, статистика голоса."""
import subprocess, numpy as np

SR = 24000


def decode_ffmpeg(path, sr=SR):
    """любой формат (mp3/ogg/flac/wav) -> float32 моно sr."""
    p = subprocess.run(['ffmpeg', '-loglevel', 'error', '-i', path, '-f', 's16le', '-ar', str(sr), '-ac', '1', '-'],
                       capture_output=True, timeout=120)
    if p.returncode != 0 or not p.stdout:
        return None
    return np.frombuffer(p.stdout, dtype='<i2').astype(np.float32) / 32768.0


def encode_ogg(x, path, sr=SR, q=5):
    s = (np.clip(x, -1, 1) * 32767).astype('<i2').tobytes()
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-f', 's16le', '-ar', str(sr), '-ac', '1', '-i', '-',
                    '-c:a', 'libvorbis', '-q:a', str(q), path], input=s, check=True, timeout=120)


def encode_mp3(x, path, sr=SR, br='128k'):
    s = (np.clip(x, -1, 1) * 32767).astype('<i2').tobytes()
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-f', 's16le', '-ar', str(sr), '-ac', '1', '-i', '-',
                    '-c:a', 'libmp3lame', '-b:a', br, path], input=s, check=True)


def _frame_db(x, sr=SR, win=0.02, hop=0.01):
    w, h = int(sr * win), int(sr * hop)
    if len(x) < w * 2:
        return np.array([-100.0])
    n = 1 + (len(x) - w) // h
    idx = np.arange(w)[None, :] + h * np.arange(n)[:, None]
    fr = x[idx]
    return 10 * np.log10(np.mean(fr * fr, axis=1) + 1e-10)


def trim_silence(x, sr=SR, pad=0.15, rel_db=35.0):
    db = _frame_db(x, sr)
    if len(db) < 3:
        return x
    thr = np.percentile(db, 95) - rel_db
    on = np.where(db > thr)[0]
    if len(on) == 0:
        return x
    a = max(0, int((on[0] * 0.01 - pad) * sr))
    b = min(len(x), int(((on[-1] + 2) * 0.01 + pad) * sr))
    return x[a:b]


def metrics(x, sr=SR):
    """snr_est (дБ), clip (доля), peak, hf_db (верх 5-11 кГц относительно всего), dur."""
    from scipy.signal import welch
    db = _frame_db(x, sr)
    snr = float(np.percentile(db, 95) - np.percentile(db, 10))
    clip = float(np.mean(np.abs(x) > 0.99))
    f, p = welch(x, fs=sr, nperseg=1024)
    hi = p[(f >= 5000) & (f <= 11000)].sum()
    tot = p[(f >= 100) & (f <= 11000)].sum() + 1e-20
    return {'snr': snr, 'clip': clip, 'peak': float(np.abs(x).max()), 'hf': float(10 * np.log10(hi / tot + 1e-12)),
            'dur': len(x) / sr}


def normalize(x, sr=SR, target_db=-26.0, peak=0.95):
    """по активной части (кадры выше порога) -> target_db RMS; потолок по пику."""
    db = _frame_db(x, sr)
    thr = np.percentile(db, 95) - 25
    act = db[db > thr]
    cur = float(np.mean(act)) if len(act) else float(db.mean())
    g = 10 ** ((target_db - cur) / 20)
    y = x * g
    m = np.abs(y).max()
    if m > peak:
        y *= peak / m
    return y.astype(np.float32)


def _frames(x, n, hop):
    k = 1 + max(0, (len(x) - n)) // hop
    return x[np.arange(n)[None, :] + hop * np.arange(k)[:, None]]


def _f0_acf(x, sr, fmin=65, fmax=420, n=1024, hop=256):
    """f0 по нормированной автокорреляции (чистый numpy: numba/librosa.yin на Colab-рантайме падал в segfault)."""
    fr = _frames(x, n, hop)
    fr = fr - fr.mean(1, keepdims=True)
    F = np.fft.rfft(fr * np.hanning(n), 2 * n, axis=1)
    ac = np.fft.irfft(np.abs(F) ** 2, axis=1)[:, :n]
    ac = ac / (ac[:, :1] + 1e-9)
    lo, hi = int(sr / fmax), int(sr / fmin)
    seg = ac[:, lo:hi]
    li = seg.argmax(1) + lo
    conf = seg.max(1)
    f0 = np.where(conf > 0.4, sr / li, 0.0)
    return f0, fr


def voice_stats(clips, sr=SR):
    """по нескольким клипам: медиана f0 (Гц), центроид (Гц), hnr (дБ). Чистый numpy."""
    f0s, cents, hnrs = [], [], []
    for x in clips:
        if len(x) < sr:
            continue
        x = np.asarray(x[: sr * 6], dtype=np.float64)
        f0, fr = _f0_acf(x, sr)
        rms = np.sqrt((fr * fr).mean(1))
        voiced = (rms > np.percentile(rms, 60)) & (f0 > 0)
        v = f0[voiced]
        v = v[(v > 70) & (v < 400)]
        if len(v) < 10:
            continue
        f0s.append(float(np.median(v)))
        mag = np.abs(np.fft.rfft(fr[voiced] * np.hanning(fr.shape[1]), axis=1))
        fq = np.fft.rfftfreq(fr.shape[1], 1.0 / sr)
        sc = (mag * fq).sum(1) / (mag.sum(1) + 1e-9)
        cents.append(float(np.median(sc)))
        hs = []
        idxs = np.where(voiced)[0][:: max(1, voiced.sum() // 40)]
        for i in idxs:
            seg = fr[i]
            ac = np.correlate(seg, seg, 'full')[len(seg) - 1:]
            lag = int(round(sr / f0[i]))
            if lag + 3 >= len(ac) or ac[0] <= 0:
                continue
            r = ac[max(1, lag - 3): lag + 4].max() / ac[0]
            r = min(max(r, 1e-3), 0.999)
            hs.append(10 * np.log10(r / (1 - r)))
        if hs:
            hnrs.append(float(np.mean(hs)))
    if not f0s:
        return None
    return {'f0': float(np.median(f0s)), 'centroid': float(np.median(cents)), 'hnr': float(np.median(hnrs)) if hnrs else 0.0}
