#!/usr/bin/env python3
"""«Зрение для звука»: картинки и текст вместо ушей (для ИИ, который читает PNG).
  python3 tools/see.py mix.mp3 [--voice vox.mp3 --music beat.mp3] [--out папка] [--seg 12] [--ascii-bars 64]
Выход в папке: overview.png (панели а–з на общей оси времени), seg_NN.png (крупно по --seg секунд),
tactile.png (низ 20–200 Гц), ascii.txt (партитура по сетке 1/16), report.txt (что видно по картинке).
Зависимости: numpy scipy librosa matplotlib soundfile ffmpeg. Это метрики/картинки, не вкус."""
import sys, os, argparse, subprocess, warnings
import numpy as np
warnings.filterwarnings('ignore')
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from scipy import signal as sg, ndimage as ndi
import librosa

SR = 44100
NOTES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']
ASC = 'CcDdEFfGgAaB'   # ascii: строчная = диез
BANDS6 = [('суб 20-60', 20, 60, '#6a3d9a'), ('бас 60-200', 60, 200, '#d62728'), ('низ-сер 200-500', 200, 500, '#ff7f0e'),
          ('серед 0.5-2к', 500, 2000, '#2ca02c'), ('присутств 2-6к', 2000, 6000, '#1f77b4'), ('верх 6-16к', 6000, 16000, '#17becf')]
C_K, C_S, C_H = '#e63946', '#2ec4b6', '#f4c20d'
plt.rcParams.update({'font.size': 8, 'axes.grid': False, 'font.family': 'DejaVu Sans'})


def db(x, floor=1e-12): return 20 * np.log10(np.maximum(x, floor))
def pdb(x, floor=1e-14): return 10 * np.log10(np.maximum(x, floor))
def nname(m): m = int(round(m)); return f'{NOTES[m % 12]}{m // 12 - 1}'


def load(path, n=None):
    out = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-f', 'f32le', '-ac', '2', '-ar', str(SR), '-'], capture_output=True).stdout
    if not out: sys.exit(f'не читается: {path}')
    x = np.frombuffer(out, np.float32).reshape(-1, 2).T.copy()
    if n is not None:
        x = x[:, :n] if x.shape[1] >= n else np.pad(x, ((0, 0), (0, n - x.shape[1])))
    return x


# ---------- громкость (K-взвешивание BS.1770, окна momentary 0.4 с / short-term 3 с) ----------
def kweight(x):
    fc, G, Q = 1681.9744509555319, 3.999843853973347, 0.7071752369554196
    K = np.tan(np.pi * fc / SR); Vh = 10 ** (G / 20); Vb = Vh ** 0.4996667741545416; a0 = 1 + K / Q + K * K
    b1 = [(Vh + Vb * K / Q + K * K) / a0, 2 * (K * K - Vh) / a0, (Vh - Vb * K / Q + K * K) / a0]
    a1 = [1, 2 * (K * K - 1) / a0, (1 - K / Q + K * K) / a0]
    fc, Q = 38.13547087613982, 0.5003270373253953
    K = np.tan(np.pi * fc / SR); a0 = 1 + K / Q + K * K
    b2 = [1, -2, 1]; a2 = [1, 2 * (K * K - 1) / a0, (1 - K / Q + K * K) / a0]
    return sg.lfilter(b2, a2, sg.lfilter(b1, a1, x, axis=-1), axis=-1)


def lufs_curve(x, win, hop=0.1):
    z = kweight(x) ** 2
    cs = np.concatenate([np.zeros((2, 1)), np.cumsum(z, axis=1, dtype=np.float64)], axis=1)
    w, h = int(win * SR), int(hop * SR)
    st = np.arange(0, x.shape[1] - w + 1, h)
    if len(st) == 0: st = np.array([0]); w = x.shape[1]
    ms = (cs[:, st + w] - cs[:, st]) / w
    return st / SR + win / 2, -0.691 + 10 * np.log10(np.maximum(ms.sum(0), 1e-12))


def lufs_integrated(m):
    g = m[m > -70]
    if len(g) == 0: return -70.0
    r = -0.691 + 10 * np.log10(np.mean(10 ** ((g + 0.691) / 10))) - 10
    g = g[g > r]
    return -0.691 + 10 * np.log10(np.mean(10 ** ((g + 0.691) / 10))) if len(g) else -70.0


# ---------- STFT-инструменты ----------
def stft_pow(y, n, hop):
    return np.abs(librosa.stft(y, n_fft=n, hop_length=hop, center=True)) ** 2


def band_db(S, n, lo, hi):
    f = np.fft.rfftfreq(n, 1 / SR); m = (f >= lo) & (f < hi)
    return pdb(S[m].sum(0) / (n * n / 4))


def flux_env(d, smooth=2):
    d = np.asarray(d, float)
    e = np.maximum(0, np.diff(d, prepend=d[0]))
    if smooth > 1: e = np.convolve(e, np.ones(smooth) / smooth, 'same')
    return e


def pick(env, t, rel, mind, floor_pct=60):
    if env.max() <= 0: return np.array([]), np.array([])
    thr = max(rel * np.percentile(env, 99.5), np.percentile(env, floor_pct) * 2 + 1e-9)
    dist = max(1, int(mind / (t[1] - t[0])))
    p, _ = sg.find_peaks(env, height=thr, distance=dist)
    return t[p], env[p] / (np.percentile(env, 99.5) + 1e-9)


# ---------- темп и сетка ----------
def fit_grid(env, tfr, bpm0):
    """Уточняем bpm и фазу по огибающей онсетов; возвращает bpm, t0 (время первой доли-кандидата)."""
    best = (-1, bpm0, 0.0)
    for bpm in np.arange(bpm0 * 0.97, bpm0 * 1.03, 0.05):
        per = 60 / bpm
        for off in np.linspace(0, per, 48, endpoint=False):
            tt = np.arange(off, tfr[-1], per / 4)
            v = np.interp(tt, tfr, env)
            sc = v[::4].sum() * 1.0 + v[2::4].sum() * 0.5 + v[1::2].sum() * 0.25
            sc /= max(1, len(tt))
            if sc > best[0]: best = (sc, bpm, off)
    return best[1], best[2]


def analyze_grid(mono22, kick_env, tfr, dur):
    oenv = librosa.onset.onset_strength(y=mono22, sr=22050, hop_length=256)
    toe = librosa.frames_to_time(np.arange(len(oenv)), sr=22050, hop_length=256)
    tempo = float(np.atleast_1d(librosa.beat.beat_track(onset_envelope=oenv, sr=22050, hop_length=256)[0])[0])
    if tempo <= 0: return None
    while tempo < 70: tempo *= 2
    while tempo > 175: tempo /= 2
    e = oenv / (oenv.max() + 1e-9)
    bpm, off = fit_grid(e, toe, tempo)
    per = 60 / bpm
    beats = np.arange(off, dur, per)
    # фаза такта: на какой из 4 долей больше всего низа (кик) — это «раз»
    kv = np.interp(beats, tfr, kick_env)
    ph = int(np.argmax([kv[i::4].sum() for i in range(4)])) if len(beats) >= 8 else 0
    t0 = beats[ph]
    while t0 - 4 * per >= -1e-6: t0 -= 4 * per
    return dict(bpm=bpm, per=per, t0=t0, step=per / 4, bar=4 * per, oenv=oenv, toe=toe)


# ---------- секции ----------
def sections(feat_t, F, dur, grid):
    """F: (кадры, признаки) на сетке ~0.5 с. Возвращает времена границ секций."""
    Z = (F - F.mean(0)) / (F.std(0) + 1e-6)
    W = 6
    nov = np.zeros(len(Z))
    for i in range(W, len(Z) - W + 1):
        nov[i] = np.linalg.norm(Z[i:i + W].mean(0) - Z[i - W:i].mean(0))
    nov = np.convolve(nov, np.ones(3) / 3, 'same')
    if nov.max() <= 0: return []
    p, pr = sg.find_peaks(nov, height=nov.mean() + 0.3 * nov.std(), distance=int(6 / (feat_t[1] - feat_t[0])), prominence=0.15 * nov.std())
    cand = [(pr['prominences'][k], feat_t[i]) for k, i in enumerate(p) if 5 < feat_t[i] < dur - 5]
    cand = sorted(cand, reverse=True)[:7]
    ts = sorted(t for _, t in cand)
    if grid:
        ts = [grid['t0'] + round((t - grid['t0']) / grid['bar']) * grid['bar'] for t in ts]
        ts = sorted(set(round(t, 3) for t in ts))
    return ts


# ---------- тональность ----------
KS_MAJ = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
KS_MIN = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])


def estimate_key(ch):
    m = ch.mean(1); res = []
    for k in range(12):
        res.append((np.corrcoef(m, np.roll(KS_MAJ, k))[0, 1], f'{NOTES[k]} мажор'))
        res.append((np.corrcoef(m, np.roll(KS_MIN, k))[0, 1], f'{NOTES[k]} минор'))
    res.sort(reverse=True)
    return res[0][1], res[0][0], res[1][1], res[1][0]


# ---------- F0 ----------
def f0_track(y22, fmin, fmax):
    f0, vf, vp = librosa.pyin(y22, fmin=fmin, fmax=fmax, sr=22050, frame_length=2048, hop_length=512)
    t = librosa.frames_to_time(np.arange(len(f0)), sr=22050, hop_length=512)
    ok = vf & np.isfinite(f0)
    m = np.full(len(f0), np.nan); m[ok] = 69 + 12 * np.log2(f0[ok] / 440)
    return t, m


def bass_pitch(x):
    """Высота басса/808: децимация до 2205 Гц, пик 28–130 Гц. Возвращает t, midi (nan = нет), уровень дБ."""
    y = sg.decimate(sg.decimate(x, 5, zero_phase=True), 4, zero_phase=True)   # 2205 Гц
    fs = SR / 20
    S = np.abs(librosa.stft(y, n_fft=2048, hop_length=110, center=True)) ** 2
    f = np.fft.rfftfreq(2048, 1 / fs); m = (f >= 28) & (f <= 130)
    sub = S[m]; fi = np.argmax(sub, 0); pk = sub[fi, np.arange(sub.shape[1])]
    lv = pdb(pk / 1e3)
    fr = f[m][fi]
    # параболическая интерполяция
    out = np.full(len(fr), np.nan)
    for j in range(len(fr)):
        i = fi[j]
        if 0 < i < sub.shape[0] - 1:
            a, b, c = np.log(sub[i - 1, j] + 1e-18), np.log(sub[i, j] + 1e-18), np.log(sub[i + 1, j] + 1e-18)
            d = 0.5 * (a - c) / (a - 2 * b + c + 1e-18)
            fr[j] = f[m][0] + (i + d) * (f[1] - f[0])
    mid = 69 + 12 * np.log2(np.maximum(fr, 1) / 440)
    thr = lv.max() - 32
    out = np.where(lv > thr, mid, np.nan)
    t = np.arange(len(out)) * 110 / fs
    return t, out, lv


# ---------- дефекты ----------
def find_clicks(x, sr=SR, maxn=400):
    d2 = np.abs(np.diff(x, 2))
    k = int(0.02 * sr)
    loc = np.sqrt(np.convolve(d2 ** 2, np.ones(k) / k, 'same')) + 1e-5
    z = d2 / loc
    idx = np.where((z > 14) & (d2 > 0.05))[0]
    if len(idx) == 0: return np.array([])
    keep = [idx[0]]
    for i in idx[1:]:
        if i - keep[-1] > int(0.01 * sr): keep.append(i)
    keep = np.array(keep)
    keep = keep[np.argsort(-d2[keep])][:maxn]
    return np.sort(keep) / sr


def find_gaps(x, sr=SR):
    """Резкие провалы до тишины среди громкого: возвращает [(t0,t1)] длиной >=60 мс."""
    h = int(0.01 * sr); n = len(x) // h
    r = np.sqrt((x[:n * h].reshape(n, h) ** 2).mean(1))
    loud = ndi.maximum_filter1d(r, 61) > 10 ** (-24 / 20)
    sil = (r < 10 ** (-55 / 20)) & loud
    out = []; i = 0
    while i < n:
        if sil[i]:
            j = i
            while j < n and sil[j]: j += 1
            if (j - i) >= 6: out.append((i * 0.01, j * 0.01))
            i = j
        else: i += 1
    return out


# ---------- основа ----------
def analyze(path, voice=None, music=None):
    X = load(path); n = X.shape[1]; dur = n / SR
    mono = X.mean(0)
    D = dict(path=path, X=X, mono=mono, dur=dur)
    D['voice'] = load(voice, n).mean(0) if voice else None
    D['music'] = load(music, n).mean(0) if music else None
    # громкость
    D['tm'], D['lm'] = lufs_curve(X, 0.4)
    D['ts'], D['ls'] = lufs_curve(X, 3.0)
    D['lufs'] = lufs_integrated(D['lm'])
    h = int(0.4 * SR // 4)
    nb = n // h
    pk = np.abs(mono[:nb * h]).reshape(nb, h).max(1)
    D['tpk'] = (np.arange(nb) + 0.5) * h / SR; D['pk'] = db(pk)
    D['peak'] = db(np.abs(X).max())
    # STFT
    D['SL'] = stft_pow(mono, 4096, 256); D['tL'] = librosa.frames_to_time(np.arange(D['SL'].shape[1]), sr=SR, hop_length=256)
    D['SH'] = stft_pow(mono, 1024, 256)
    k_db = band_db(D['SL'], 4096, 40, 120)
    D['kdb'] = k_db
    kick_env = flux_env(k_db, 3)
    # сетка
    m22 = librosa.resample(mono, orig_sr=SR, target_sr=22050)
    D['y22'] = m22
    D['grid'] = analyze_grid(m22, kick_env, D['tL'], dur)
    # события
    tL = D['tL']
    snr = band_db(D['SH'], 1024, 200, 2000)
    hf = D['SH'][np.fft.rfftfreq(1024, 1 / SR) >= 4000]
    flat = np.exp(np.mean(np.log(hf + 1e-12), 0)) / (np.mean(hf, 0) + 1e-12)
    snare_env = flux_env(snr, 3) * (0.2 + flat) ** 2
    hat_env = flux_env(band_db(D['SH'], 1024, 6000, 16000), 2)
    D['env'] = dict(kick=kick_env, snare=snare_env, hat=hat_env)
    D['hits'] = {}
    D['hits']['kick'] = pick(kick_env, tL, 0.30, 0.09)
    D['hits']['snare'] = pick(snare_env, tL, 0.5, 0.12)
    D['hits']['hat'] = pick(hat_env, tL, 0.30, 0.03)
    # общий onset
    D['oenv'] = librosa.onset.onset_strength(y=m22, sr=22050, hop_length=256)
    D['toe'] = librosa.frames_to_time(np.arange(len(D['oenv'])), sr=22050, hop_length=256)
    # мел для overview
    Sm = librosa.feature.melspectrogram(y=mono, sr=SR, n_fft=2048, hop_length=512, n_mels=160, fmin=30, fmax=16000, power=2.0)
    D['mel'] = librosa.power_to_db(Sm, ref=1.0, top_db=None); D['melt'] = librosa.frames_to_time(np.arange(Sm.shape[1]), sr=SR, hop_length=512)
    D['melf'] = librosa.mel_frequencies(n_mels=160, fmin=30, fmax=16000)
    # хрома
    harm = librosa.effects.harmonic(m22, margin=3)
    ch = librosa.feature.chroma_cqt(y=harm, sr=22050, hop_length=1024)
    D['chroma'] = ch; D['cht'] = librosa.frames_to_time(np.arange(ch.shape[1]), sr=22050, hop_length=1024)
    D['key'] = estimate_key(ch)
    # F0
    src = D['voice'][:] if D['voice'] is not None else None
    if src is not None:
        y = librosa.resample(src, orig_sr=SR, target_sr=22050); D['f0src'] = 'стем голоса'
        D['f0'] = f0_track(y, 65, 1000)
    elif D['dur'] < 400:
        D['f0src'] = 'гармоническая часть микса (ненадёжно)'
        D['f0'] = f0_track(harm, 80, 800)
    # полосы во времени (доля в общей мощности окна)
    SB = stft_pow(mono, 4096, 1024); tb = librosa.frames_to_time(np.arange(SB.shape[1]), sr=SR, hop_length=1024)
    tot = SB[(np.fft.rfftfreq(4096, 1 / SR) >= 20)].sum(0)
    bd = []
    for _, lo, hi, _c in BANDS6:
        e = SB[(np.fft.rfftfreq(4096, 1 / SR) >= lo) & (np.fft.rfftfreq(4096, 1 / SR) < hi)].sum(0)
        bd.append(e)
    k = 10
    sm = lambda a: np.convolve(a, np.ones(k) / k, 'same')
    totS = sm(tot) + 1e-14
    D['bands'] = [pdb(sm(e) / totS) for e in bd]; D['tb'] = tb
    D['bandabs'] = [pdb(sm(e) / (4096 ** 2 / 4)) for e in bd]
    # стерео
    w = int(0.5 * SR); nw = n // w
    L, R = X[0, :nw * w].reshape(nw, w), X[1, :nw * w].reshape(nw, w)
    M, Sd = (L + R) / 2, (L - R) / 2
    D['tst'] = (np.arange(nw) + 0.5) * 0.5
    D['width'] = db(np.sqrt((Sd ** 2).mean(1)) / (np.sqrt((M ** 2).mean(1)) + 1e-9), 1e-4)
    D['corr'] = np.array([np.corrcoef(L[i], R[i])[0, 1] if L[i].std() > 1e-6 and R[i].std() > 1e-6 else 1.0 for i in range(nw)])
    # голос против музыки
    if D['voice'] is not None and D['music'] is not None:
        v, mu = D['voice'], D['music']
        nw2 = n // w
        vr = np.sqrt((v[:nw2 * w].reshape(nw2, w) ** 2).mean(1)); mr = np.sqrt((mu[:nw2 * w].reshape(nw2, w) ** 2).mean(1))
        Sv = stft_pow(v, 2048, 1024); Sm_ = stft_pow(mu, 2048, 1024)
        f = np.fft.rfftfreq(2048, 1 / SR); mm = (f >= 1000) & (f <= 4000)
        tv = librosa.frames_to_time(np.arange(Sv.shape[1]), sr=SR, hop_length=1024)
        D['vm'] = (D['tst'], db(vr), db(mr))
        D['mask'] = (tv, pdb(Sm_[mm].sum(0)) - pdb(Sv[mm].sum(0)), pdb(Sv[mm].sum(0)))
    # секции
    ft = np.arange(0.25, dur - 0.25, 0.5)
    def at(t, tt, a): return np.interp(t, tt, a)
    F = np.stack([at(ft, D['tm'], D['lm'])] + [at(ft, tb, b) for b in D['bands']] +
                 [at(ft, tb, D['bandabs'][1] * 0.0) + at(ft, D['tL'], pdb(np.convolve(D['env']['hat'], np.ones(40) / 40, 'same'), 1e-9))], 1)
    D['sec'] = sections(ft, F, dur, D['grid'])
    # низ
    xl = sg.sosfiltfilt(sg.butter(4, [20, 200], 'band', fs=SR, output='sos'), mono)
    D['low'] = xl
    D['bp'] = bass_pitch(xl)
    D['clicks'] = find_clicks(mono); D['gaps'] = find_gaps(mono)
    return D


# ---------- вспомогательное рисование ----------
def grid_lines(ax, D, t0=None, t1=None, sixteenth=False, a_beat=0.12, a_bar=0.35, color='w'):
    g = D['grid']
    if not g: return
    lo = 0 if t0 is None else t0; hi = D['dur'] if t1 is None else t1
    step = g['step'] if sixteenth else g['per']
    k0 = int(np.ceil((lo - g['t0']) / step)); k1 = int(np.floor((hi - g['t0']) / step))
    for k in range(k0, k1 + 1):
        t = g['t0'] + k * step
        isbar = (k % (16 if sixteenth else 4) == 0); isbeat = sixteenth and k % 4 == 0
        if isbar: ax.axvline(t, color=color, alpha=a_bar, lw=0.8)
        elif isbeat: ax.axvline(t, color=color, alpha=a_beat * 1.6, lw=0.5)
        else: ax.axvline(t, color=color, alpha=a_beat * (0.8 if sixteenth else 1), lw=0.4)


def sec_lines(ax, D, label=False, color='#ffffff'):
    for i, t in enumerate(D['sec']):
        ax.axvline(t, color=color, ls='--', lw=1.0, alpha=0.9)
    if label:
        for i, t in enumerate([0] + D['sec']):
            ax.text(t + 0.3, 0.02, f'секция {i + 1}', transform=ax.get_xaxis_transform(), fontsize=7, color='k', va='bottom',
                    bbox=dict(fc='w', ec='none', alpha=0.75, pad=1))


def label(ax, s):
    ax.text(0.003, 0.97, s, transform=ax.transAxes, va='top', ha='left', fontsize=8, weight='bold', zorder=10,
            bbox=dict(fc='w', ec='#999', alpha=0.85, pad=1.5))


def bar_of(D, t):
    g = D['grid']
    return int(np.floor((t - g['t0']) / g['bar'])) + 1 if g else None


def set_time_axis(ax, dur, D=None):
    step = 5 if dur < 60 else 10
    ax.set_xticks(np.arange(0, dur + 0.1, step)); ax.set_xlim(0, dur)
    ax.tick_params(axis='x', labelsize=7, labelbottom=True, length=2)
    ax.tick_params(axis='y', labelsize=7)


# ---------- overview ----------
def draw_overview(D, out):
    dur = D['dur']; has_st = 'vm' in D
    names = ['a', 'b', 'c', 'd', 'e', 'f', 'g'] + (['h'] if has_st else [])
    hr = [1.15, 2.2, 1.25, 1.3, 1.25, 1.2, 0.95] + ([1.1] if has_st else [])
    fig, axs = plt.subplots(len(names), 1, figsize=(16, 10), dpi=100, sharex=True, gridspec_kw=dict(height_ratios=hr))
    fig.subplots_adjust(left=0.06, right=0.925, top=0.945, bottom=0.035, hspace=0.34)
    g = D['grid']
    key = D['key']
    fig.suptitle(f"{os.path.basename(D['path'])}  |  {dur:.1f} с  |  {('%.1f bpm' % g['bpm']) if g else 'bpm не найден'}  |  "
                 f"{key[0]} (r={key[1]:.2f})  |  {D['lufs']:.1f} LUFS  |  пик {D['peak']:.1f} dBFS", fontsize=10, y=0.985)
    # a. громкость
    ax = axs[0]
    ax.plot(D['tpk'], D['pk'], color='#bbb', lw=0.7, label='пик 0.1 с (dBFS)')
    ax.plot(D['tm'], D['lm'], color='#e76f51', lw=1.0, label='momentary 0.4 с (LUFS)')
    ax.plot(D['ts'], D['ls'], color='#264653', lw=2.0, label='short-term 3 с (LUFS)')
    top = np.argsort(-D['lm'])[:40]; sel = []
    for i in top:
        if all(abs(D['tm'][i] - D['tm'][j]) > 4 for j in sel): sel.append(i)
        if len(sel) >= 4: break
    for i in sel:
        ax.plot(D['tm'][i], D['lm'][i], 'v', color='#e63946', ms=5)
        ax.text(D['tm'][i], D['lm'][i] + 1.2, f"{D['lm'][i]:.1f}", fontsize=6.5, ha='center', color='#e63946')
    lo = max(-45, np.percentile(D['lm'], 1) - 4); ax.set_ylim(lo, max(D['pk'].max(), D['lm'].max()) + 4)
    ax.set_ylabel('дБ', fontsize=7); sec_lines(ax, D, True, '#444'); ax.legend(loc='upper right', fontsize=6.5, ncol=3, framealpha=0.85)
    if g:
        bt = [g['t0'] + k * g['bar'] for k in range(-1, int((dur - g['t0']) / g['bar']) + 2)]
        ticks = [(t, bar_of(D, t)) for t in bt if 0 <= t <= dur and bar_of(D, t) % 4 == 1 and bar_of(D, t) >= 1]
        sx = ax.secondary_xaxis('top'); sx.set_xticks([t for t, _ in ticks]); sx.set_xticklabels([f't{b}' for _, b in ticks], fontsize=6.5)
        sx.tick_params(length=2)
    label(ax, 'а. громкость, пики, секции (сверху — такты)')
    # b. спектрограмма
    ax = axs[1]
    M = D['mel']; vmax = np.percentile(M, 99.7); vmin = vmax - 80
    im = ax.imshow(M, origin='lower', aspect='auto', cmap='magma', vmin=vmin, vmax=vmax,
                   extent=[0, D['melt'][-1], 0, M.shape[0]], interpolation='nearest')
    fq = [100, 300, 1000, 3000, 8000, 16000]
    ax.set_yticks([np.argmin(abs(D['melf'] - f)) + 0.5 for f in fq]); ax.set_yticklabels([f'{f // 1000}k' if f >= 1000 else str(f) for f in fq], fontsize=7)
    grid_lines(ax, D); sec_lines(ax, D)
    label(ax, 'б. лог-мел спектрограмма 30 Гц–16 кГц, дБ; линии: доли/такты')
    cax = fig.add_axes([0.932, axs[1].get_position().y0, 0.008, axs[1].get_position().height])
    cb = fig.colorbar(im, cax=cax); cb.ax.tick_params(labelsize=6); cb.set_label('дБ', fontsize=6)
    # c. кардиограмма
    ax = axs[2]
    oe = D['oenv'] / (D['oenv'].max() + 1e-9)
    ax.fill_between(D['toe'], 0, oe, color='#999', alpha=0.5, lw=0, step='mid'); ax.plot(D['toe'], oe, color='#555', lw=0.5)
    for key_, col, y, mk in [('kick', C_K, 1.18, 'o'), ('snare', C_S, 1.38, 's'), ('hat', C_H, 1.58, '|')]:
        t, v = D['hits'][key_]
        if len(t): ax.scatter(t, np.full(len(t), y), c=col, s=(14 if key_ != 'hat' else 28), marker=mk, lw=0.7, alpha=0.9)
    ax.set_ylim(-0.05, 1.7); ax.set_yticks([1.18, 1.38, 1.58]); ax.set_yticklabels(['кик', 'снейр', 'хэт'], fontsize=7)
    for tl_, col in zip(ax.get_yticklabels(), [C_K, C_S, '#b8920a']): tl_.set_color(col)
    grid_lines(ax, D, color='#000', a_beat=0.10, a_bar=0.3); sec_lines(ax, D, False, '#444')
    label(ax, 'в. ритм: onset-сила (серое) и удары: кик 40–120 Гц / снейр 0.2–2к+шум / хэт >6к')
    # d. хрома
    ax = axs[3]
    ch = D['chroma']; ax.imshow(ch, origin='lower', aspect='auto', cmap='viridis', extent=[0, D['cht'][-1], 0, 12], interpolation='nearest')
    ax.set_yticks(np.arange(12) + 0.5); ax.set_yticklabels([n if '#' not in n else '' for n in NOTES], fontsize=6)
    sec_lines(ax, D)
    label(ax, f"г. хромаграмма; тональность: {key[0]} (r={key[1]:.2f}), 2-я: {key[2]} ({key[3]:.2f})")
    # e. F0
    ax = axs[4]
    if 'f0' in D:
        t, m = D['f0']
        voiced = np.isfinite(m)
        mlo, mhi = (np.nanmin(m) - 2, np.nanmax(m) + 2) if voiced.sum() > 3 else (48, 72)
        mlo = np.floor(mlo); mhi = np.ceil(mhi)
        # пауза: непрерывные безголосые участки >=0.25 с
        i = 0
        while i < len(voiced):
            if not voiced[i]:
                j = i
                while j < len(voiced) and not voiced[j]: j += 1
                if t[min(j, len(t) - 1)] - t[i] >= 0.25: ax.axvspan(t[i], t[min(j, len(t) - 1)], color='#ccd5e0', alpha=0.7, lw=0)
                i = j
            else: i += 1
        ax.scatter(t[voiced], m[voiced], s=3, c='#023e8a')
        ax.set_ylim(mlo, mhi)
        yt = [mm for mm in range(int(mlo), int(mhi) + 1) if mm % 12 in (0, 4, 7)] or [int(mlo)]
        ax.set_yticks(yt); ax.set_yticklabels([nname(v) for v in yt], fontsize=6.5)
        for mm in range(int(mlo), int(mhi) + 1): ax.axhline(mm, color='#000', alpha=0.05 if mm % 12 else 0.2, lw=0.4)
        label(ax, f"д. F0 (pyin по: {D['f0src']}); серое = паузы ≥0.25 с")
    else:
        ax.text(0.5, 0.5, 'F0 не считался (трек длинный)', transform=ax.transAxes, ha='center'); label(ax, 'д. F0')
    sec_lines(ax, D, False, '#444')
    # f. полосы
    ax = axs[5]
    for (nm, lo_, hi_, col), b in zip(BANDS6, D['bands']): ax.plot(D['tb'], b, color=col, lw=1.0, label=nm)
    ax.set_ylim(-45, 0); ax.set_ylabel('дБ к сумме', fontsize=7); sec_lines(ax, D, False, '#444')
    ax.legend(loc='upper right', fontsize=6, ncol=6, framealpha=0.9, handlelength=1.2, columnspacing=0.8)
    label(ax, 'е. баланс 6 полос (доля мощности окна 0.5 с)')
    # g. стерео
    ax = axs[6]
    ax.plot(D['tst'], D['corr'], color='#2a9d8f', lw=1.0, label='корреляция L/R')
    ax.axhline(0, color='#999', lw=0.5); ax.set_ylim(-1.05, 1.05); ax.set_ylabel('корр.', fontsize=7)
    ax2 = ax.twinx(); ax2.plot(D['tst'], D['width'], color='#e9c46a', lw=1.2, label='ширина S/M, дБ')
    ax2.set_ylim(-40, 5); ax2.tick_params(labelsize=7); ax2.set_ylabel('S/M дБ', fontsize=7)
    sec_lines(ax, D, False, '#444')
    h1, l1 = ax.get_legend_handles_labels(); h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, loc='upper right', fontsize=6.5, ncol=2, framealpha=0.9)
    label(ax, 'ж. стерео: корреляция (внизу <0 = фаза) и ширина')
    # h. голос/музыка
    if has_st:
        ax = axs[7]
        t, vd, md = D['vm']
        ax.plot(t, vd, color='#e63946', lw=1.2, label='голос, дБ'); ax.plot(t, md, color='#1d3557', lw=1.2, label='музыка, дБ')
        ax.set_ylim(max(-70, min(vd.min(), md.min()) - 2), max(vd.max(), md.max()) + 4); ax.set_ylabel('дБFS RMS', fontsize=7)
        ax2 = ax.twinx(); tv, mk, vv = D['mask']
        ax2.fill_between(tv, 0, np.clip(mk, -20, 30), where=(vv > pdb(1e-9) + 0) & (vv > np.percentile(vv, 30)), color='#f4a261', alpha=0.55, lw=0, label='маскировка 1–4к (музыка−голос, дБ)')
        ax2.axhline(0, color='#f4a261', lw=0.6); ax2.set_ylim(-20, 30); ax2.tick_params(labelsize=7)
        h1, l1 = ax.get_legend_handles_labels(); h2, l2 = ax2.get_legend_handles_labels()
        ax.legend(h1 + h2, l1 + l2, loc='upper right', fontsize=6.5, ncol=3, framealpha=0.9); sec_lines(ax, D, False, '#444')
        label(ax, 'з. голос против музыки; оранжевое >0 = музыка громче голоса в 1–4 кГц')
    for a in axs: set_time_axis(a, dur)
    axs[-1].set_xlabel('время, с')
    fig.savefig(out); plt.close(fig)


# ---------- сегменты ----------
def draw_seg(D, i, t0, t1, out):
    x = D['mono']; a, b = int(t0 * SR), int(min(t1, D['dur']) * SR); y = x[a:b]; t1 = b / SR
    S = librosa.feature.melspectrogram(y=y, sr=SR, n_fft=2048, hop_length=128, n_mels=192, fmin=30, fmax=16000, power=2.0)
    M = librosa.power_to_db(S, ref=1.0, top_db=None); mf = librosa.mel_frequencies(n_mels=192, fmin=30, fmax=16000)
    fig = plt.figure(figsize=(14, 9), dpi=100)
    gs = fig.add_gridspec(3, 1, height_ratios=[3.2, 1.3, 1.4], left=0.06, right=0.93, top=0.94, bottom=0.05, hspace=0.28)
    ax0, ax1, ax2 = [fig.add_subplot(gs[k]) for k in range(3)]
    vmax = np.percentile(D['mel'], 99.7)
    im = ax0.imshow(M, origin='lower', aspect='auto', cmap='magma', vmin=vmax - 80, vmax=vmax, extent=[t0, t1, 0, M.shape[0]], interpolation='nearest')
    fq = [60, 100, 200, 500, 1000, 2000, 4000, 8000, 16000]
    ax0.set_yticks([np.argmin(abs(mf - f)) + 0.5 for f in fq]); ax0.set_yticklabels([f'{f / 1000:g}k' if f >= 1000 else str(f) for f in fq], fontsize=7)
    grid_lines(ax0, D, t0, t1, True, 0.12, 0.5)
    cax = fig.add_axes([0.94, ax0.get_position().y0, 0.01, ax0.get_position().height]); cb = fig.colorbar(im, cax=cax); cb.ax.tick_params(labelsize=6)
    # метки ударов
    yb = ax0.get_ylim()[1]
    for key_, col, lab, yy in [('kick', C_K, 'K', 0.97), ('snare', C_S, 'S', 0.90), ('hat', C_H, 'h', 0.83)]:
        t, v = D['hits'][key_]; m = (t >= t0) & (t < t1)
        for tt in t[m]:
            if key_ == 'hat': ax0.plot(tt, yy * yb, '|', color=col, ms=6, mew=1.2)
            else: ax0.text(tt, yy * yb, lab, color=col, fontsize=9, weight='bold', ha='center', va='center',
                           bbox=dict(fc='k', ec='none', alpha=0.6, pad=0.5))
    for tt in D['sec']:
        if t0 <= tt < t1: ax0.axvline(tt, color='w', ls='--', lw=1.2)
    bt = f", такты {bar_of(D, t0)}–{bar_of(D, t1 - 1e-3)}" if D['grid'] else ''
    ax0.set_title(f"сегмент {i:02d}: {t0:.1f}–{t1:.1f} с{bt}  |  K кик, S снейр, | хэт; тонкие линии 1/16, жирные — такт, белый пунктир — граница секции", fontsize=9)
    # волна
    nb = 1500; edges = np.linspace(0, len(y), nb + 1).astype(int)
    mn = np.array([y[e0:max(e1, e0 + 1)].min() for e0, e1 in zip(edges[:-1], edges[1:])]); mx = np.array([y[e0:max(e1, e0 + 1)].max() for e0, e1 in zip(edges[:-1], edges[1:])])
    tt = t0 + (edges[:-1] + edges[1:]) / 2 / SR
    ax1.fill_between(tt, mn, mx, color='#1d3557', lw=0.3)
    ax1.set_ylim(-1.05, 1.05); ax1.set_xlim(t0, t1); grid_lines(ax1, D, t0, t1, True, 0.12, 0.45, '#888')
    c = D['clicks']; c = c[(c >= t0) & (c < t1)]
    ax1.plot(c, np.full(len(c), 0.96), 'v', color='#e63946', ms=5, label=f'щелчок? ({len(c)})')
    gp = [(p, q) for p, q in D['gaps'] if q > t0 and p < t1]
    for p, q in gp: ax1.axvspan(p, q, color='#ff00ff', alpha=0.35, lw=0)
    if gp: ax1.plot([], [], 's', color='#ff00ff', alpha=0.5, label=f'провал до тишины ({len(gp)})')
    ax1.legend(loc='lower right', fontsize=7, ncol=2, framealpha=0.9)
    ax1.set_ylabel('амплитуда', fontsize=7); ax1.tick_params(labelsize=7)
    # кардиограмма
    m = (D['toe'] >= t0) & (D['toe'] < t1); oe = D['oenv'] / (D['oenv'].max() + 1e-9)
    ax2.fill_between(D['toe'][m], 0, oe[m], color='#999', alpha=0.6, lw=0, step='mid')
    for key_, col, yy in [('kick', C_K, 1.15), ('snare', C_S, 1.3), ('hat', C_H, 1.45)]:
        t, v = D['hits'][key_]; mm = (t >= t0) & (t < t1)
        ax2.vlines(t[mm], 0, np.clip(v[mm], 0.1, 1.2) * 0.9 if key_ != 'hat' else 0.3, color=col, lw=1.6)
        ax2.scatter(t[mm], np.full(mm.sum(), yy), c=col, s=14, marker='o' if key_ != 'hat' else '|')
    ax2.set_ylim(-0.05, 1.6); ax2.set_xlim(t0, t1); grid_lines(ax2, D, t0, t1, True, 0.15, 0.5, '#000')
    ax2.set_yticks([1.15, 1.3, 1.45]); ax2.set_yticklabels(['кик', 'снейр', 'хэт'], fontsize=7); ax2.set_xlabel('время, с', fontsize=8); ax2.tick_params(labelsize=7)
    ax0.set_xlim(t0, t1); ax0.tick_params(axis='x', labelsize=7)
    fig.savefig(out); plt.close(fig)


# ---------- tactile ----------
def draw_tactile(D, out):
    dur = D['dur']; xl = D['low']
    fig, axs = plt.subplots(3, 1, figsize=(16, 9), dpi=100, sharex=True, gridspec_kw=dict(height_ratios=[1.3, 1.3, 1.2]))
    fig.subplots_adjust(left=0.06, right=0.98, top=0.93, bottom=0.06, hspace=0.3)
    h = int(0.02 * SR); n = len(xl) // h
    r = np.sqrt((xl[:n * h].reshape(n, h) ** 2).mean(1)); tr = (np.arange(n) + 0.5) * 0.02
    xs = sg.sosfiltfilt(sg.butter(4, [20, 60], 'band', fs=SR, output='sos'), D['mono']); xk = sg.sosfiltfilt(sg.butter(4, [40, 120], 'band', fs=SR, output='sos'), D['mono'])
    es = np.sqrt((xs[:n * h].reshape(n, h) ** 2).mean(1)); ek = np.sqrt((xk[:n * h].reshape(n, h) ** 2).mean(1))
    ax = axs[0]
    ax.plot(tr, db(r), color='#222', lw=0.8, label='RMS 20–200 Гц (20 мс), дБ')
    ax.plot(tr, db(es), color='#6a3d9a', lw=0.8, alpha=0.8, label='саб 20–60'); ax.plot(tr, db(ek), color=C_K, lw=0.8, alpha=0.8, label='кик-полоса 40–120')
    ax.set_ylim(max(-70, db(r).max() - 55), db(r).max() + 3); ax.set_ylabel('дБ', fontsize=8)
    ax.legend(loc='upper right', fontsize=7, ncol=3); label(ax, 'уровень низа: провалы = затухания/«дыры» в басе')
    ax = axs[1]
    ax.fill_between(tr, 0, es / (es.max() + 1e-9), color='#6a3d9a', alpha=0.6, lw=0, label='огибающая саба/808 (лин.)')
    ax.fill_between(tr, 0, ek / (ek.max() + 1e-9), color=C_K, alpha=0.5, lw=0, label='огибающая кика (лин.)')
    t, v = D['hits']['kick']; ax.vlines(t, 1.02, 1.12, color=C_K, lw=1.5)
    ax.set_ylim(0, 1.15); ax.legend(loc='upper right', fontsize=7, ncol=2); label(ax, 'форма: кик vs 808 (отметки сверху — найденные кики)')
    ax = axs[2]
    tp, mp, lv = D['bp']
    ax.scatter(tp, mp, s=4, c=np.clip(lv - lv.max(), -32, 0), cmap='viridis')
    ok = np.isfinite(mp)
    if ok.sum() > 3:
        lo, hi = int(np.nanmin(mp)) - 1, int(np.nanmax(mp)) + 2; ax.set_ylim(lo, hi)
        ax.set_yticks(range(lo, hi)); ax.set_yticklabels([nname(v) for v in range(lo, hi)], fontsize=7)
        for mm in range(lo, hi): ax.axhline(mm, color='#000', alpha=0.06, lw=0.4)
    label(ax, 'высота басса/808 (пик 28–130 Гц; цвет = уровень)')
    for a in axs:
        grid_lines(a, D, color='#000', a_beat=0.10, a_bar=0.35); sec_lines(a, D, False, '#444'); set_time_axis(a, dur)
    g = D['grid']
    if g:
        bt = [g['t0'] + k * g['bar'] for k in range(0, int((dur - g['t0']) / g['bar']) + 1)]
        ticks = [(t, bar_of(D, t)) for t in bt if t >= 0 and bar_of(D, t) % 2 == 1]
        sx = axs[0].secondary_xaxis('top'); sx.set_xticks([t for t, _ in ticks]); sx.set_xticklabels([f'{b}' for _, b in ticks], fontsize=6.5)
    axs[-1].set_xlabel('время, с (сверху — номера тактов)')
    fig.suptitle('осязание: только низ 20–200 Гц', fontsize=10)
    fig.savefig(out); plt.close(fig)


# ---------- ASCII ----------
def make_ascii(D, nbars_max):
    g = D['grid']
    if not g: return 'bpm не найден: сетка 1/16 недоступна\n'
    step, t0, dur = g['step'], g['t0'], D['dur']
    nb = int((dur - t0) / g['bar'])
    first = 0 if nb <= nbars_max else max(0, min(nb - nbars_max, int(np.argmax(ndi.uniform_filter1d(np.interp(t0 + (np.arange(nb) + 0.5) * g['bar'], D['tm'], D['lm']), 8)) - nbars_max // 2)))
    use = range(first, min(nb, first + nbars_max))
    def steps(key_):
        t, v = D['hits'][key_]; dd = {}
        for tt, vv in zip(t, v):
            k = int(round((tt - t0) / step)); dd.setdefault(k, []).append(vv)
        return dd
    K, Sn, H = steps('kick'), steps('snare'), steps('hat')
    kth = np.median(D['hits']['kick'][1]) if len(D['hits']['kick'][1]) else 1; sth = np.median(D['hits']['snare'][1]) if len(D['hits']['snare'][1]) else 1
    # голос / бас на шаг
    def pc_chars(tt, mm, kstep, minlen=1):
        res = {}
        for k in use:
            pass
        return res
    vt = vm = None
    if 'f0' in D: vt, vm = D['f0']
    bt, bm, blv = D['bp']
    # уровень громкости на шаг
    ms = D['mono']; hstep = int(step * SR)
    L = []
    for k in range(first * 16, (first + len(use)) * 16):
        a = int((t0 + k * step) * SR); seg = ms[max(a, 0):a + hstep]
        L.append(db(np.sqrt((seg ** 2).mean()) if len(seg) else 0.0))
    L = np.array(L); top = np.percentile(L, 95)
    blk = '▁▂▃▄▅▆▇█'
    out = [f"# партитура: {os.path.basename(D['path'])}  bpm {g['bpm']:.1f}  такты {first + 1}–{first + len(use)} из ~{nb} (1 такт = 16 шагов 1/16)",
           f"# K/S: x — удар, X — сильный; H: x — один, X — ролл (≥2 в шаге); 8: нота басса (C c D d E F f G g A a B, строчная = диез; - тянется; . пусто);",
           f"# V: нота голоса (то же, источник F0: {D.get('f0src', 'нет')}); L: громкость шага (▁ тихо … █ громко, диапазон −28 дБ от p95), · почти тишина",
           f"# секции начинаются на тактах: {', '.join(str(bar_of(D, t)) for t in D['sec']) or '—'}", '']
    def pcs(tarr, marr, k):
        a, b = t0 + k * step, t0 + (k + 1) * step
        m = (tarr >= a) & (tarr < b) & np.isfinite(marr)
        if m.sum() == 0: return None
        return int(round(np.median(marr[m]))) % 12
    for bi in use:
        row = {'K': '', 'S': '', 'H': '', '8': '', 'V': '', 'L': ''}
        prevb = prevv = None
        for s in range(16):
            k = bi * 16 + s
            kv = K.get(k); row['K'] += '.' if not kv else ('X' if max(kv) > kth * 1.2 else 'x')
            sv = Sn.get(k); row['S'] += '.' if not sv else ('X' if max(sv) > sth * 1.2 else 'x')
            hv = H.get(k); row['H'] += '.' if not hv else ('X' if len(hv) > 1 else 'x')
            p = pcs(bt, bm, k)
            if p is None: row['8'] += '.'; prevb = None
            else:
                row['8'] += '-' if (prevb == p and not kv) else ASC[p]; prevb = p
            if vt is not None:
                p = pcs(vt, vm, k)
                if p is None: row['V'] += '.'; prevv = None
                else: row['V'] += '-' if prevv == p else ASC[p]; prevv = p
            else: row['V'] += '.'
            lv = L[k - first * 16]
            row['L'] += '·' if lv < top - 50 else blk[int(np.clip((lv - (top - 28)) / 28 * 8, 0, 7.99))]
        out.append(f"{bi + 1:3d} K {row['K']}  S {row['S']}  H {row['H']}  8 {row['8']}  V {row['V']}  L {row['L']}")
        if (bi + 1) % 4 == 0: out.append('')
    return '\n'.join(out) + '\n'


# ---------- отчёт ----------
def make_report(D):
    L = []; dur = D['dur']; g = D['grid']
    L.append(f"{os.path.basename(D['path'])}: {dur:.1f} с, {('%.1f bpm (%.1f тактов)' % (g['bpm'], (dur - g['t0']) / g['bar'])) if g else 'bpm не определён'}, "
             f"тональность по хроме {D['key'][0]} (r={D['key'][1]:.2f}, 2-я {D['key'][2]}); {D['lufs']:.1f} LUFS, пик {D['peak']:.1f} dBFS, LRA-размах momentary {np.percentile(D['lm'], 95) - np.percentile(D['lm'], 10):.1f} дБ.")
    b = [0] + D['sec'] + [dur]
    parts = []
    for i in range(len(b) - 1):
        m = (D['tm'] >= b[i]) & (D['tm'] < b[i + 1])
        k = ((D['hits']['kick'][0] >= b[i]) & (D['hits']['kick'][0] < b[i + 1])).sum(); h = ((D['hits']['hat'][0] >= b[i]) & (D['hits']['hat'][0] < b[i + 1])).sum()
        sec = max(b[i + 1] - b[i], 1e-3)
        parts.append(f"{i + 1}: {b[i]:.0f}–{b[i + 1]:.0f} с, {D['lm'][m].mean() if m.any() else -70:.1f} LUFS, кик {k / sec:.1f}/с, хэт {h / sec:.1f}/с")
    L.append(f"Секции ({len(b) - 1}) — граница = резкая смена громкости/спектра: " + '; '.join(parts) + '.')
    if len(b) > 2:
        lv = [D['lm'][(D['tm'] >= b[i]) & (D['tm'] < b[i + 1])].mean() for i in range(len(b) - 1)]
        iu = int(np.argmax(lv)); L.append(f"Громче всего секция {iu + 1} ({lv[iu]:.1f} LUFS), тише всего {int(np.argmin(lv)) + 1} ({min(lv):.1f}); разница {max(lv) - min(lv):.1f} дБ.")
    lowshare = max(np.mean(D['bands'][0]), np.mean(D['bands'][1]))
    if lowshare < -25: L.append(f"ВНИМАНИЕ: низа почти нет (суб/бас {lowshare:.0f} дБ к сумме) — похоже на сухой голос/соло без ударных; «кик/снейр/хэт», сетка и бас ниже — артефакты слогов, не ритм-секция.")
    kt = D['hits']['kick'][0]; st = D['hits']['snare'][0]; ht = D['hits']['hat'][0]
    L.append(f"Удары за трек: кик {len(kt)}, снейр {len(st)}, хэт {len(ht)}" + (f"; на сетке 1/16 лежат: кик {on_grid(D, kt):.0f} %, снейр {on_grid(D, st):.0f} %, хэт {on_grid(D, ht):.0f} % (≈50 % у случайных; допуск ±1/4 шага)." if g else '.'))
    bn = [(nm, np.mean(bd)) for (nm, *_), bd in zip(BANDS6, D['bands'])]
    hi_ = max(bn, key=lambda p: p[1]); lo_ = min(bn, key=lambda p: p[1])
    L.append('Полосы (доля мощности, дБ): ' + ', '.join(f'{n.split()[0]} {v:.0f}' for n, v in bn) + f"; доминирует {hi_[0]}, слабее всего {lo_[0]}.")
    # пустоты и скачки
    dl = np.diff(D['lm'])
    jumps = [(D['tm'][i + 1], dl[i]) for i in range(len(dl)) if min(D['lm'][i], D['lm'][i + 1]) > -55]
    big = []
    for t, d in sorted(jumps, key=lambda p: -abs(p[1])):
        if abs(d) >= 5 and all(abs(t - q) > 3 for q, _ in big): big.append((t, d))
        if len(big) >= 4: break
    L.append(('Скачки momentary-громкости ≥5 дБ за 0.1 с: ' + ', '.join(f'{t:.1f} с ({d:+.0f} дБ)' for t, d in sorted(big)) + '.') if big else 'Скачков громкости ≥5 дБ за 0.1 с нет.')
    low = D['lm'] < np.percentile(D['lm'], 90) - 22
    L.append(f"Тихие провалы (momentary ≥22 дБ ниже типичного): {low.mean() * 100:.0f} % времени; провалов до почти-тишины среди громкого (≥60 мс): {len(D['gaps'])}" + (' (' + ', '.join(f'{p:.1f} с' for p, _ in D['gaps'][:5]) + ')' if D['gaps'] else '') + f"; кандидатов в щелчки (2-я разность): {len(D['clicks'])}" + (' (' + ', '.join(f'{c:.1f}' for c in D['clicks'][:5]) + ')' if len(D['clicks']) else '') + '.')
    L.append(f"Стерео: корреляция L/R средняя {D['corr'].mean():.2f}, минимум {D['corr'].min():.2f}" + (' (есть участки в противофазе)' if D['corr'].min() < -0.2 else '') + f"; ширина S/M средняя {D['width'].mean():.0f} дБ" + (' — почти моно' if D['width'].mean() < -25 else '') + '.')
    bt_, bm_, blv = D['bp']; vb = np.isfinite(bm_)
    if vb.sum() > 5:
        pcs_ = np.round(bm_[vb]).astype(int) % 12; u, c = np.unique(pcs_, return_counts=True); top = np.argsort(-c)[:3]
        L.append(f"Бас/808: определённая высота в {vb.mean() * 100:.0f} % кадров, чаще всего ноты {', '.join(NOTES[u[i]] for i in top)}; диапазон {nname(np.nanmin(bm_))}–{nname(np.nanmax(bm_))}.")
    if 'f0' in D:
        t, m = D['f0']; v = np.isfinite(m)
        if v.sum() > 5:
            L.append(f"F0 ({D['f0src']}): озвучено {v.mean() * 100:.0f} % времени, диапазон {nname(np.nanpercentile(m, 3))}–{nname(np.nanpercentile(m, 97))}, медиана {nname(np.nanmedian(m))}" + ('.' if D['voice'] is not None else ' — по миксу надёжность низкая.'))
        else: L.append(f"F0 ({D['f0src']}): озвученных кадров почти нет (<{v.sum()}).")
    if 'vm' in D:
        t, vd, md = D['vm']; tv, mk, vv = D['mask']
        act = vv > np.percentile(vv, 40)
        L.append(f"Голос против музыки: голос там, где звучит, в среднем {np.mean((vd - md)[vd > -55]) if (vd > -55).any() else float('nan'):+.1f} дБ к музыке (RMS); на активных кадрах музыка громче голоса в 1–4 кГц у {(mk[act] > 0).mean() * 100:.0f} % (медиана {np.median(mk[act]):+.1f} дБ) — это зона конкуренции.")
    # плотность по тактам
    if g and len(kt) > 4:
        nbar = int((dur - g['t0']) / g['bar']); cnt = np.array([((kt >= g['t0'] + i * g['bar']) & (kt < g['t0'] + (i + 1) * g['bar'])).sum() for i in range(nbar)])
        emp = [i + 1 for i in range(nbar) if cnt[i] == 0]
        L.append(f"Кик в такте: медиана {np.median(cnt):.0f}, тактов без кика {len(emp)}" + (': ' + ','.join(map(str, emp[:10])) + ('…' if len(emp) > 10 else '') if emp else '') + '.')
    L.append('Всё выше — по картинкам и метрикам (спектрограмма/кардиограмма), а не по слуху: тембр, «хомяк», приятность хука и каша слоёв не оцениваются.')
    return '\n'.join(L) + '\n'


def on_grid(D, ts):
    g = D['grid']
    if not g or len(ts) == 0: return 0.0
    d = np.abs(((ts - g['t0'] + g['step'] / 2) % g['step']) - g['step'] / 2)
    return float((d < g['step'] * 0.25).mean() * 100)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('audio'); ap.add_argument('--voice'); ap.add_argument('--music'); ap.add_argument('--out', default='see_out')
    ap.add_argument('--seg', type=float, default=12); ap.add_argument('--ascii-bars', type=int, default=64)
    ap.add_argument('--max-seg', type=int, default=12, help='не больше столько seg_NN.png')
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    D = analyze(a.audio, a.voice, a.music)
    draw_overview(D, os.path.join(a.out, 'overview.png'))
    nseg = int(np.ceil(D['dur'] / a.seg))
    for i in range(min(nseg, a.max_seg)):
        draw_seg(D, i + 1, i * a.seg, (i + 1) * a.seg, os.path.join(a.out, f'seg_{i + 1:02d}.png'))
    draw_tactile(D, os.path.join(a.out, 'tactile.png'))
    open(os.path.join(a.out, 'ascii.txt'), 'w').write(make_ascii(D, a.ascii_bars))
    rep = make_report(D); open(os.path.join(a.out, 'report.txt'), 'w').write(rep)
    print(rep)


if __name__ == '__main__':
    main()
