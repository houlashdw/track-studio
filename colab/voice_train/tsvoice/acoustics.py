"""Аудио-утилиты (numpy/scipy/ffmpeg): метрики качества, обрезка тишины, нормализация, ogg, статистика голоса."""
import subprocess, numpy as np

SR = 24000


def decode_ffmpeg(path, sr=SR):
    """любой формат (mp3/ogg/flac/wav) -> float32 моно sr."""
    p = subprocess.run(['ffmpeg', '-loglevel', 'error', '-i', path, '-f', 's16le', '-ar', str(sr), '-ac', '1', '-'],
                       capture_output=True)
    if p.returncode != 0 or not p.stdout:
        return None
    return np.frombuffer(p.stdout, dtype='<i2').astype(np.float32) / 32768.0


def encode_ogg(x, path, sr=SR, q=5):
    s = (np.clip(x, -1, 1) * 32767).astype('<i2').tobytes()
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-f', 's16le', '-ar', str(sr), '-ac', '1', '-i', '-',
                    '-c:a', 'libvorbis', '-q:a', str(q), path], input=s, check=True)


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


def voice_stats(clips, sr=SR):
    """по нескольким клипам: медиана f0 (Гц), центроид (Гц), hnr (дБ). Нужен librosa."""
    import librosa
    f0s, cents, hnrs = [], [], []
    for x in clips:
        if len(x) < sr:
            continue
        x = x[: sr * 6]
        fr = 1024
        f0 = librosa.yin(x, fmin=65, fmax=420, sr=sr, frame_length=2048, hop_length=256)
        rms = librosa.feature.rms(y=x, frame_length=2048, hop_length=256)[0]
        n = min(len(f0), len(rms))
        f0, rms = f0[:n], rms[:n]
        voiced = rms > np.percentile(rms, 60)
        v = f0[voiced]
        v = v[(v > 70) & (v < 400)]
        if len(v) < 10:
            continue
        f0s.append(float(np.median(v)))
        sc = librosa.feature.spectral_centroid(y=x, sr=sr, n_fft=1024, hop_length=256)[0][:n]
        cents.append(float(np.median(sc[voiced])))
        # hnr: нормированный пик автокорреляции в кадрах вокруг f0
        fr_len = 1024
        hs = []
        idxs = np.where(voiced)[0][:: max(1, voiced.sum() // 40)]
        for i in idxs:
            seg = x[i * 256: i * 256 + fr_len]
            if len(seg) < fr_len or f0[i] <= 0:
                continue
            seg = seg - seg.mean()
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
