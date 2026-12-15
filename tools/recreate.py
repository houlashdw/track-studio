#!/usr/bin/env python3
"""Пересборка референса (v33): analyze -> spec.json (статы), render -> mp3 локальным движком (generate(prompt,{ref})), compare -> метрики.
  python3 tools/recreate.py analyze REF.wav --out spec.json [--dur 51.2]
  python3 tools/recreate.py render spec.json --out DIR [--seed N] [--k 0.8] [--bank bank.zip] [--ubm only|mix] [--prompt "..."] [--name v]
  python3 tools/recreate.py compare REF.wav spec.json RENDER_DIR_or_mp3 [--json f]
Только librosa/scipy/numpy (+ playwright для render). Аудио референса в репо не кладём; в spec только числа (без аудио).
Спек: bpm, phase (с первой сильной доли), nbars, key {root, mode}, secs [{bars, db, name}], loud (дБ по тактам), pat (по секциям: kick/snare/hat/perc —
вероятности 16 шагов), bars (по тактам: бинарные шаги k/s/h/p), bass (по тактам: ноты {s,d,m,v}), lead (по тактам: ноты), chords (корень pc по тактам),
motif, spectrum (7 полос, центроид, ширина)."""
import sys, os, json, argparse, time
import numpy as np

SR = 22050
HOP = 256
MODES = {'minor': [0, 2, 3, 5, 7, 8, 10], 'harmonic': [0, 2, 3, 5, 7, 8, 11], 'phrygian': [0, 1, 3, 5, 7, 8, 10], 'dorian': [0, 2, 3, 5, 7, 9, 10],
         'major': [0, 2, 4, 5, 7, 9, 11], 'mixolydian': [0, 2, 4, 5, 7, 9, 10], 'lydian': [0, 2, 4, 6, 7, 9, 11], 'phrygdom': [0, 1, 4, 5, 7, 8, 10],
         'melmin': [0, 2, 3, 5, 7, 9, 11]}
BANDS = [(20, 60), (60, 150), (150, 400), (400, 1000), (1000, 2500), (2500, 6000), (6000, 11000)]


def load(path, dur=None, sr=SR):
    import librosa
    y, _ = librosa.load(path, sr=sr, mono=False)
    y = np.atleast_2d(y)
    if dur: y = y[:, :int(dur * sr)]
    return y


def kweight_db(x, sr, win=None):
    """громкость куска (LUFS по BS.1770, pyloudnorm; для кусков <0,4 с — RMS-дБ)"""
    try:
        import pyloudnorm as pln
        if len(x) >= int(.42 * sr): return np.array([pln.Meter(sr).integrated_loudness(x.astype(np.float64))])
    except Exception: pass
    return np.array([20 * np.log10(np.sqrt((x ** 2).mean() + 1e-12))])


def band_flux(S, f, lo, hi):
    m = (f >= lo) & (f < hi)
    e = np.log1p(S[m].sum(0) * 10)
    d = np.maximum(0, np.diff(e, prepend=e[0]))
    return d


def find_grid(y, sr):
    """bpm + фаза сетки долей по онсет-огибающей: перебор bpm с шагом .02 и фазы, взвешенная сумма на долях и 16-х"""
    import librosa
    oenv = librosa.onset.onset_strength(y=y, sr=sr, hop_length=HOP, aggregate=np.median)
    fr = sr / HOP
    best = (-1, None, None)
    for bpm in np.arange(80, 180.001, .05):
        spb = 60 / bpm * fr  # кадров на долю
        ts = np.arange(0, len(oenv), spb / 4)  # шаги 1/16 фаза 0
        for ph16 in np.arange(0, spb, .5):  # фаза в кадрах
            idx = np.round(ph16 + np.arange(0, len(oenv) - ph16, spb / 4)).astype(int)
            idx = idx[idx < len(oenv)]
            w = np.where(np.arange(len(idx)) % 4 == 0, 1.0, .45)
            sc = (oenv[idx] * w).sum() / len(idx)
            if sc > best[0]: best = (sc, bpm, ph16 / fr)
    # уточнение вокруг лучшего
    bpm0, ph0 = best[1], best[2]
    best2 = (-1, bpm0, ph0)
    for bpm in np.arange(bpm0 - .3, bpm0 + .3001, .01):
        spb = 60 / bpm * fr
        for ph in np.arange(ph0 - .06, ph0 + .0601, .004):
            idx = np.round(ph * fr + np.arange(0, len(oenv) - ph * fr, spb / 4)).astype(int)
            idx = idx[(idx >= 0) & (idx < len(oenv))]
            w = np.where(np.arange(len(idx)) % 4 == 0, 1.0, .45)
            sc = (oenv[idx] * w).sum() / len(idx)
            if sc > best2[0]: best2 = (sc, bpm, ph)
    return float(best2[1]), float(best2[2]), oenv


def key_of(y, sr, bass=None):
    import librosa
    C = librosa.feature.chroma_cqt(y=y, sr=sr, hop_length=512, n_chroma=12, fmin=librosa.note_to_hz('C2'))
    ch = C.mean(1)
    out = []
    for name, sc in MODES.items():
        for root in range(12):
            w = np.full(12, -.25)
            for i, d in enumerate(sc): w[(root + d) % 12] = 1.0
            w[root] = 1.7; w[(root + sc[4]) % 12] = 1.3; w[(root + sc[2]) % 12] = 1.2
            a = ch - ch.mean(); b = w - w.mean()
            out.append((float((a * b).sum() / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-9)), root, name))
    if bass:
        bh = np.zeros(12)
        for n in bass: bh[int(n['m']) % 12] += n['d']
        bh /= bh.sum() + 1e-9
        out = [(sc + .6 * bh[r] + (0 if nm in ('minor', 'major') else -.05) - (.03 if nm in ('minor', 'major') else 0) * 0, r, nm) for sc, r, nm in out]
    out.sort(reverse=True)
    return out, ch


def hz2midi(f): return 69 + 12 * np.log2(f / 440.0)


def notes_from_pitch(f0, voiced, conf, t0, spb, hop, sr, nbars, min_steps=1, maxsemi=.8, lo=0, hi=200):
    """ряд высот (кадры) -> ноты {bar, s, d(в шагах), m}: сегмент меняется при скачке >maxsemi или паузе; окончание — по кадру"""
    n = len(f0)
    m = np.where(voiced & (f0 > 0), hz2midi(np.maximum(f0, 1)), np.nan)
    ts = (np.arange(n) * hop / sr) - t0
    sd = spb / 4
    segs = []; cur = None
    for i in range(n):
        if np.isnan(m[i]) or m[i] < lo or m[i] > hi:
            if cur is not None: segs.append(cur); cur = None
            continue
        if cur is None: cur = [i, i, [m[i]]]
        else:
            if abs(m[i] - np.median(cur[2][-5:])) > maxsemi: segs.append(cur); cur = [i, i, [m[i]]]
            else: cur[1] = i; cur[2].append(m[i])
    if cur is not None: segs.append(cur)
    out = []
    for a, b, ms in segs:
        if b - a < 2: continue
        t_on = ts[a]; t_off = ts[b] + hop / sr
        s0 = int(round(t_on / sd)); s1 = max(s0 + 1, int(round(t_off / sd)))
        if s0 < 0 or s0 >= nbars * 16: continue
        if s1 - s0 < min_steps: continue
        s1 = min(s1, nbars * 16)
        out.append({'bar': s0 // 16, 's': s0 % 16, 'd': int(s1 - s0), 'm': float(np.round(np.median(ms))), 'v': float(np.mean(conf[a:b + 1]))})
    return out


def merge_same(notes):
    """склейка соседних нот той же высоты без паузы (дрожание pyin)"""
    notes = sorted(notes, key=lambda n: n['bar'] * 16 + n['s'])
    out = []
    for n in notes:
        if out:
            p = out[-1]; pe = p['bar'] * 16 + p['s'] + p['d']; ns = n['bar'] * 16 + n['s']
            if abs(p['m'] - n['m']) < .5 and ns - pe <= 1:
                p['d'] = ns + n['d'] - (p['bar'] * 16 + p['s']); continue
        out.append(dict(n))
    return out


def split_to_bars(notes):
    """ноты, пересекающие границу такта, остаются у такта начала (длину режем до конца такта)"""
    for n in notes: n['d'] = int(max(1, min(n['d'], 16 - n['s'])))
    return notes


def step_feats(S, f, t0, spb, nbars, fr, bands):
    """признаки по шагам 1/16: для каждой полосы поток спектра в окне ±1 кадр (+ допуск свинга) вокруг шага; нормировка скользящим 90-м перцентилем по 4 тактам"""
    sd = spb / 16
    out = {}
    for nm, (lo, hi) in bands.items():
        fl = band_flux(S, f, lo, hi)
        v = np.zeros(nbars * 16)
        for st in range(nbars * 16):
            i = int(round((t0 + st * sd) * fr)); v[st] = fl[max(0, i - 1):i + 3].max() if i < len(fl) else 0
        nz = np.zeros(nbars * 16)
        for b in range(nbars):
            a = max(0, b - 2) * 16; e = min(nbars, b + 3) * 16
            p = np.percentile(v[a:e], 93) + 1e-9
            nz[b * 16:(b + 1) * 16] = v[b * 16:(b + 1) * 16] / p
        out[nm] = nz
    return out


DR_BANDS = {'k': (35, 120), 'sb': (180, 420), 'sh': (2500, 7000), 'h': (7000, 11000), 'm': (1200, 4500)}


def drum_steps(S, f, t0, spb, nbars, fr):
    F = step_feats(S, f, t0, spb, nbars, fr, DR_BANDS)
    pat = [{'k': [0.0] * 16, 's': [0.0] * 16, 'h': [0.0] * 16, 'p': [0.0] * 16} for _ in range(nbars)]
    for st in range(nbars * 16):
        b, s = st // 16, st % 16
        k, sb, sh, h, m = F['k'][st], F['sb'][st], F['sh'][st], F['h'][st], F['m'][st]
        isS = sb >= .75 and sh >= .55
        if isS: pat[b]['s'][s] = round(min(1.0, .5 + .25 * (sb + sh)), 2)
        elif k >= .85 and sb < 1.2: pat[b]['k'][s] = round(min(1.0, .45 + .4 * k), 2)
        if k >= 1.1 and isS and sb < 1.4: pat[b]['k'][s] = round(min(1.0, .45 + .3 * k), 2)
        if h >= .9 and not (isS and h < 1.4): pat[b]['h'][s] = round(min(1.0, .3 + .4 * h), 2)
        if m >= 1.0 and not isS and k < .85 and h < .9: pat[b]['p'][s] = round(min(1.0, .3 + .3 * m), 2)
    return pat


def cqt_track(y, sr, fmin_note, nbins, lo, hi, hop=512, rel_db=14, mf=5, fscale=1.0):
    """монофонная линия по CQT: argmax по кадру в диапазоне MIDI lo..hi, кадры тише (макс по треку − rel_db) отбрасываем; медианный фильтр"""
    import librosa
    from scipy.signal import medfilt
    C = np.abs(librosa.cqt(y, sr=sr, hop_length=hop, fmin=librosa.note_to_hz(fmin_note), n_bins=nbins, bins_per_octave=12, filter_scale=fscale))
    m0 = int(round(librosa.note_to_midi(fmin_note)))
    midi = np.arange(nbins) + m0
    sel = (midi >= lo) & (midi <= hi)
    Cs = C[sel]; ms = midi[sel]
    am = Cs.argmax(0); mxv = Cs.max(0)
    ref = np.percentile(mxv, 95)
    ok = mxv > ref * 10 ** (-rel_db / 20)
    tr = ms[am].astype(float); tr[~ok] = np.nan
    # медианный фильтр по высоте (NaN как -1)
    z = np.where(np.isnan(tr), -1, tr); z = medfilt(z, mf); tr = np.where(z < 0, np.nan, z)
    return tr, mxv, hop / sr


def notes_from_track(tr, hop_s, t0, spb, nbars, min_steps=1):
    sd = spb / 16; n = len(tr); segs = []; cur = None
    for i in range(n):
        if np.isnan(tr[i]):
            if cur is not None: segs.append(cur); cur = None
            continue
        if cur is None or abs(tr[i] - cur[2]) > .5: 
            if cur is not None: segs.append(cur)
            cur = [i, i, tr[i]]
        else: cur[1] = i
    if cur is not None: segs.append(cur)
    out = []
    for a, b, m in segs:
        ta = a * hop_s - t0; tb = (b + 1) * hop_s - t0
        s0 = int(round(ta / sd)); s1 = int(round(tb / sd))
        if s1 - s0 < min_steps or s0 < 0 or s0 >= nbars * 16: continue
        out.append({'bar': s0 // 16, 's': s0 % 16, 'd': int(min(s1 - s0, nbars * 16 - s0)), 'm': float(m), 'v': 1.0})
    return out


def analyze(path, dur=None, verbose=True, key=None):
    import librosa
    from scipy.signal import butter, sosfilt
    t_start = time.time()
    Y = load(path, dur)
    sr = SR
    y = Y.mean(0)
    D = len(y) / sr
    log = (lambda *a: print(*a, flush=True)) if verbose else (lambda *a: None)
    bpm, phase, oenv = find_grid(y, sr)
    spb = 60 / bpm * 4  # такт, с
    beat = 60 / bpm
    log('bpm %.2f phase %.3f' % (bpm, phase))
    # --- сильная доля: из 4 кандидатов — сдвиг, при котором такты лучше всего сегментируют (энергия НЧ-флюкса и смена хромы на границах)
    S = np.abs(librosa.stft(y, n_fft=2048, hop_length=HOP)) ** 2
    f = librosa.fft_frequencies(sr=sr, n_fft=2048)
    fl_low = band_flux(S, f, 35, 120)
    chroma = librosa.feature.chroma_cqt(y=y, sr=sr, hop_length=HOP, fmin=librosa.note_to_hz('C2'), n_chroma=12)
    chd = np.linalg.norm(np.diff(chroma, axis=1, prepend=chroma[:, :1]), axis=0)
    fr = sr / HOP
    best = (-1, 0)
    for k in range(4):
        t0 = phase + k * beat
        idx = np.round((t0 + np.arange(0, D - t0, spb)) * fr).astype(int); idx = idx[idx < len(fl_low) - 3]
        sc = sum(fl_low[i:i + 3].max() + 2 * chd[i:i + 3].max() for i in idx) / max(1, len(idx))
        if sc > best[0]: best = (sc, k)
    t0 = phase + best[1] * beat
    if t0 > spb * .5 + beat: t0 -= spb
    while t0 - spb > -beat * 1.5: t0 -= spb  # первая «такт-0» не позже начала
    if t0 < -beat * 1.5: t0 += spb
    nbars = int(np.floor((D - t0) / spb + .15))
    log('downbeat t0 %.3f nbars %d' % (t0, nbars))
    sd = spb / 16
    # --- громкость по тактам
    bw = int(round(spb * sr))
    i0 = int(round(max(0, t0) * sr))
    segs = [y[int(round((t0 + b * spb) * sr)):int(round((t0 + (b + 1) * spb) * sr))] for b in range(nbars)]
    loud = []
    for sg in segs:
        sg = sg if len(sg) > 100 else np.zeros(100)
        loud.append(float(kweight_db(sg, sr, len(sg))[0]))
    loud = np.array(loud)
    # --- признаки по тактам и сегментация
    cen = librosa.feature.spectral_centroid(y=y, sr=sr, n_fft=2048, hop_length=HOP)[0]
    def bar_slice(arr, b):
        a = int(round((t0 + b * spb) * fr)); e = int(round((t0 + (b + 1) * spb) * fr)); return arr[max(0, a):max(a + 1, e)]
    feat = np.array([[loud[b], np.log(bar_slice(cen, b).mean() + 1), np.log1p(bar_slice(band_flux(S, f, 7000, 11000), b).sum()), np.log1p(bar_slice(fl_low, b).sum())] for b in range(nbars)])
    z = (feat - feat.mean(0)) / (feat.std(0) + 1e-6); z[:, 0] *= 2.0
    cuts = segment(z, minlen=2, maxsec=5)
    secs = []
    for a, b in zip([0] + cuts, cuts + [nbars]): secs.append({'b0': a, 'bars': b - a, 'db': float(np.median(loud[a:b]))})
    mxdb = max(s['db'] for s in secs)
    for s in secs: s['db'] = round(s['db'] - mxdb, 1)
    # --- ударные: поток по полосам в шагах 1/16, нормировка скользящая
    bars_pat = drum_steps(S, f, t0, spb, nbars, fr)
    # --- голосование по секциям
    pat = []
    for sc in secs:
        P = {}
        for kk in ('k', 's', 'h', 'p'):
            M = np.array([bars_pat[b][kk] for b in range(sc['b0'], sc['b0'] + sc['bars'])]) > 0
            P[kk] = [round(float(x), 2) for x in M.mean(0)]
        pat.append(P)
    # --- бас: CQT-трекер низа (MIDI 24..50), лид: CQT по гармонической части (MIDI 52..92)
    tr, mxv, hs = cqt_track(sosfilt(butter(4, 250 / (sr / 2), 'low', output='sos'), y), sr, 'C1', 36, 24, 50, rel_db=24, mf=7, fscale=.7)
    bass = merge_same(notes_from_track(tr, hs, t0, spb, nbars, 1))
    yh = librosa.effects.harmonic(y, margin=2.0)
    tr2, mx2, hs2 = cqt_track(sosfilt(butter(4, 160 / (sr / 2), 'high', output='sos'), yh), sr, 'C3', 60, 52, 92, rel_db=10, mf=5, fscale=1.0)
    lead = merge_same(notes_from_track(tr2, hs2, t0, spb, nbars, 1))
    # --- аккорды по тактам (корень pc): шаблон трезвучия по хроме такта и басовой ноте
    ch_bar = []
    for b in range(nbars):
        a = int(round((t0 + b * spb) * fr)); e = int(round((t0 + (b + 1) * spb) * fr))
        ch_bar.append(chroma[:, max(0, a):max(a + 1, e)].mean(1))
    # --- тональность
    ks, chall = key_of(y, sr, bass)
    root, mode = ks[0][1], ks[0][2]
    if key: root, mode = int(key[0]), key[1]; ks = [(1.0, root, mode)] + ks[:3]
    log('key', root, mode, round(ks[0][0], 3), 'alt', ks[1][1:], round(ks[1][0], 3))
    chords = []
    scale = MODES[mode]
    for b in range(nbars):
        c = ch_bar[b]
        bn = [n for n in bass if n['bar'] == b]
        bass_w = np.zeros(12)
        for n in bn: bass_w[int(n['m']) % 12] += n['d']
        best = (-9, 0)
        for r in range(12):
            for third in (3, 4):
                tpl = np.zeros(12); tpl[r] = 1; tpl[(r + third) % 12] = .8; tpl[(r + 7) % 12] = .7
                sc_ = (c * tpl).sum() / (np.linalg.norm(c) * np.linalg.norm(tpl) + 1e-9) + .25 * bass_w[r] / (bass_w.sum() + 1e-9) - (0 if ((r - root) % 12) in scale else .08)
                if sc_ > best[0]: best = (sc_, r)
        chords.append(int((best[1] - root) % 12))
    # --- мотив хука: самое повторяющееся окно 2-4 такта лида (ступени по pc от тоники) в самой громкой секции
    motif = find_motif(lead, secs, root, nbars)
    # --- спектр
    sp = {}
    Sall = S.mean(1)
    tot = Sall.sum()
    sp['bands'] = [round(float(10 * np.log10(Sall[(f >= lo) & (f < hi)].sum() / tot + 1e-12)), 1) for lo, hi in BANDS]
    sp['centroid'] = round(float(cen.mean() * sr / 2 / (S.shape[0] - 1) * (S.shape[0] - 1) / (sr / 2) * 1.0 if False else cen.mean()), 1)
    mid = (Y.mean(0)); side = (Y[0] - Y[-1]) / 2 if Y.shape[0] > 1 else np.zeros_like(mid)
    sp['width_db'] = round(float(10 * np.log10((side ** 2).mean() / ((mid ** 2).mean() + 1e-12) + 1e-12)), 1)
    secbands = []
    for sc in secs:
        a = int(round((t0 + sc['b0'] * spb) * fr)); e = int(round((t0 + (sc['b0'] + sc['bars']) * spb) * fr))
        Sx = S[:, a:e].mean(1)
        secbands.append({'bands': [round(float(10 * np.log10(Sx[(f >= lo) & (f < hi)].sum() / Sx.sum() + 1e-12)), 1) for lo, hi in BANDS], 'centroid': round(float(cen[a:e].mean()), 1)})
    sp['secs'] = secbands
    # раскладка нот по тактам
    bb = [[] for _ in range(nbars)]; ll = [[] for _ in range(nbars)]
    for n in split_to_bars(bass): bb[n['bar']].append({'s': n['s'], 'd': n['d'], 'm': int(n['m']), 'v': round(n['v'], 2)})
    for n in split_to_bars(lead): ll[n['bar']].append({'s': n['s'], 'd': n['d'], 'm': int(n['m']), 'v': round(n['v'], 2)})
    # секции: имена по громкости/порядку
    names = name_sections(secs)
    for s, nm in zip(secs, names): s['name'] = nm
    spec = {'v': 1, 'bpm': round(bpm, 3), 'phase': round(t0, 4), 'nbars': nbars, 'dur': round(nbars * spb, 3), 'key': {'root': int(root), 'mode': mode, 'alt': [[int(a[1]), a[2], round(a[0], 3)] for a in ks[1:4]], 'r': round(ks[0][0], 3)},
            'secs': secs, 'loud': [round(float(x - mxdb), 1) for x in loud], 'pat': pat, 'bars': bars_pat, 'bass': bb, 'lead': ll, 'chords': chords, 'motif': motif, 'spectrum': sp,
            'diag': {'sec': 'cuts at bars %s' % cuts, 'bass_cov': round(float(np.mean([1 if x else 0 for x in bb])), 2), 'lead_cov': round(float(np.mean([1 if x else 0 for x in ll])), 2),
                     'bass_notes': len(bass), 'lead_notes': len(lead), 'time_s': round(time.time() - t_start, 1)}}
    return spec


def name_sections(secs):
    """имена для движка: db >= -1.5 от максимума -> hook; первая тихая -> intro; остальные тихие -> verse (после хука — break)"""
    out = []; seen_hook = False
    for i, s in enumerate(secs):
        if s['db'] >= -1.5: out.append('hook'); seen_hook = True
        elif i == 0: out.append('intro')
        elif seen_hook: out.append('break')
        else: out.append('verse')
    return out


def segment(z, minlen=2, maxsec=5, thr=1.25):
    """жадная сегментация по тактам: ищем границы с наибольшим расстоянием между средними окон слева/справа (до 3 тактов), пока скачок > thr"""
    n = len(z)
    d = np.zeros(n)
    for b in range(minlen, n - minlen + 1):
        l = z[max(0, b - 3):b].mean(0); r = z[b:b + 3].mean(0)
        d[b] = np.linalg.norm(l - r)
    cuts = []
    dd = d.copy()
    while len(cuts) < maxsec - 1:
        b = int(np.argmax(dd))
        if dd[b] < thr: break
        cuts.append(b); dd[max(0, b - minlen):b + minlen] = 0
    return sorted(cuts)


def find_motif(lead, secs, root, nbars):
    byb = {}
    for n in lead: byb.setdefault(n['bar'], []).append((n['s'], int((n['m'] - root) % 12)))
    best = None
    im = int(np.argmax([s['db'] for s in secs]))
    cand_bars = list(range(secs[im]['b0'], secs[im]['b0'] + secs[im]['bars']))
    for L in (4, 2, 3):
        for a in range(nbars - L + 1):
            win = set((b - a, s, pc) for b in range(a, a + L) for (s, pc) in byb.get(b, []))
            if len(win) < 3: continue
            sim = 0; cnt = 0
            for a2 in range(0, nbars - L + 1):
                if abs(a2 - a) < L: continue
                w2 = set((b - a2, s, pc) for b in range(a2, a2 + L) for (s, pc) in byb.get(b, []))
                if not w2: continue
                sim += len(win & w2) / len(win | w2); cnt += 1
            sc = (sim / max(1, cnt)) * (len(win) ** .3) * (1.0 + .15 * (a in cand_bars))
            if best is None or sc > best[0]: best = (sc, a, L)
    if best is None: return None
    a, L = best[1], best[2]
    notes = [n for n in lead if a * 16 <= n['bar'] * 16 + n['s'] < (a + L) * 16]
    return {'start': a, 'bars': L, 'score': round(best[0], 3), 'notes': [{'b': n['bar'] - a, 's': n['s'], 'd': n['d'], 'pc': int((n['m'] - root) % 12), 'm': int(n['m'])} for n in notes]}


# ---------------------------------------------------------------- render (headless Chrome)
def render(spec_path, out, seed=1, k=None, bank=None, ubm='only', prompt=None, name='v', keep=False):
    import threading, http.server, functools, base64, zipfile
    from playwright.sync_api import sync_playwright
    ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app')
    spec = json.load(open(spec_path))
    if k is not None: spec['k'] = float(k)
    os.makedirs(out, exist_ok=True)
    class Q(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a, **kw): pass
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=ROOT)); threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = 'http://127.0.0.1:%d/index.html' % srv.server_port; lib = 'http://127.0.0.1:%d/lib/' % srv.server_port
    JS = """async([pr,seed,ref,ubm,hasb])=>{const o={seed,noStore:true,ref,keepStems:false};if(hasb){o.ubm=ubm}const r=await TSL.generate(pr,o);const b=TSL.wavBlob(r.L,r.R),u=new Uint8Array(await b.arrayBuffer());let s='';for(let i=0;i<u.length;i+=32768)s+=String.fromCharCode.apply(null,u.subarray(i,i+32768));
      const I=r.info,E=TSL.lastEvents;return{b64:btoa(s),info:{line:I.line,profile:I.profile,bpm:I.bpm,ms:I.ms,root:I.root,mode:I.mode,ref:I.ref,ub:I.ub&&{mode:I.ub.mode,nfound:I.ub.nfound}},ev:E}}"""
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox'])
        ctx = b.new_context(); ctx.add_init_script("window.TS_LIB_BASE='%s'" % lib)
        ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith('http://127.0.0.1') or r.request.url.startswith('data:') or r.request.url.startswith('blob:') else r.abort())
        pg = ctx.new_page(); pg.on('pageerror', lambda e: print('PAGE ERROR', str(e)[:200])); pg.goto(url); pg.wait_for_function('!!window.TSL', timeout=60000)
        if bank:
            pg.set_input_files('#ubFile', bank); pg.wait_for_function("document.querySelector('#ubSt').textContent.includes('Импортировано')", timeout=180000)
        r = pg.evaluate(JS, [prompt if prompt is not None else hint_prompt(spec), seed, spec, ubm, bool(bank)]); b.close()
    wav = os.path.join(out, name + '.wav'); open(wav, 'wb').write(base64.b64decode(r['b64']))
    json.dump({'info': r['info'], 'ev': r['ev']}, open(os.path.join(out, name + '_info.json'), 'w'))
    mp3 = os.path.join(out, name + '.mp3')
    dur = (spec.get('dur') or 0) + 2.9
    os.system('ffmpeg -loglevel error -y -i %s %s -ac 2 -b:a 192k %s' % (wav, ('-t %.3f' % dur) if dur else '', mp3))
    print(mp3, r['info'].get('line'), r['info'].get('ref'))
    return mp3, wav, r


def hint_prompt(spec):
    """слова-подсказки из спектра: тёмный/яркий и т.п. (центроид микса: низкий -> dark)"""
    c = spec.get('spectrum', {}).get('centroid', 2000)
    words = []
    if c < 1500: words.append('dark')
    return ' '.join(words)


# ---------------------------------------------------------------- compare
def compare(ref_path, spec, got_path, ev_struct=None, out_json=None, dur=None):
    import librosa
    from scipy.signal import butter, sosfilt
    sp = spec
    ref = analyze_for_compare(ref_path, sp['dur'], t0=sp['phase'])
    got = analyze_for_compare(got_path, sp['dur'], t0=0.0, bpm=sp['bpm'], fwd=True)
    res = {}
    # grid
    res['bpm_ref'] = sp['bpm']; res['bpm_got'] = got['bpm']
    res['phase_got'] = got['phase_off']
    # key
    res['key_ref'] = [sp['key']['root'], sp['key']['mode']]; res['key_got'] = got['key']
    # loud per bar corr, section lengths
    n = min(len(sp['loud']), len(got['loud']))
    lr = np.array(sp['loud'][:n]); lg = np.array(got['loud'][:n])
    res['loud_corr'] = float(np.corrcoef(lr, lg)[0, 1]) if n > 2 else None
    res['loud_rmse_db'] = float(np.sqrt(np.mean(((lr - lr.mean()) - (lg - lg.mean())) ** 2)))
    res['secs_ref'] = [s['bars'] for s in sp['secs']]
    secg = []
    res['sec_db_ref'] = [s['db'] for s in sp['secs']]
    sd_got = []
    for s in sp['secs']:
        sd_got.append(round(float(np.median(lg[s['b0']:s['b0'] + s['bars']])) - float(lg.max()), 1))
    res['sec_db_got'] = sd_got
    res.update(cmp_struct(sp, got, n, ''))
    if ev_struct is not None:
        res.update(cmp_struct(sp, ev_struct, n, 'ev_'))
        res['det_ceiling'] = cmp_struct(ev_struct, got, n, '', ref_is_struct=True)   # детектор по аудио против собственных событий движка: потолок аудио-метрики
    # motif: ступени pc последовательности
    res['motif'] = motif_cmp(sp.get('motif'), got['lead'], sp['key']['root'], n)
    if ev_struct is not None: res['ev_motif'] = motif_cmp(sp.get('motif'), ev_struct['lead'], sp['key']['root'], n)
    # spectrum
    res['centroid_ref'] = sp['spectrum']['centroid']; res['centroid_got'] = got['centroid']
    res['bands_ref'] = sp['spectrum']['bands']; res['bands_got'] = got['bands']
    res['bands_rmse_db'] = float(np.sqrt(np.mean((np.array(sp['spectrum']['bands']) - np.array(got['bands'])) ** 2)))
    res['width_ref'] = sp['spectrum']['width_db']; res['width_got'] = got['width_db']
    res['lufs_got'] = got['lufs']; res['tp_got'] = got['tp']; res['clips'] = got['clips']; res['lufs_ref'] = ref['lufs']
    res['hook_gt_rest'] = bool(sd_got[int(np.argmax([s['db'] for s in sp['secs']]))] >= max(sd_got) - .6)
    if out_json: json.dump(res, open(out_json, 'w'), indent=1)
    return res


def cmp_struct(sp, got, n, pre, ref_is_struct=False):
    res = {}
    for kk, nm in (('k', 'kick'), ('s', 'snare'), ('h', 'hat'), ('p', 'perc')):
        agree = []; tp = fp = fn = 0
        for b in range(n):
            rr = (np.array(sp['bars'][b][kk]) > 0).astype(int); gg = (np.array(got['bars'][b][kk]) > 0).astype(int) if b < len(got['bars']) else np.zeros(16, int)
            agree.append(float((rr == gg).mean()))
            tp += int((rr & gg).sum()); fp += int(((1 - rr) & gg).sum()); fn += int((rr & (1 - gg)).sum())
        res[pre + 'pat_agree_' + nm] = round(float(np.mean(agree)), 3); res[pre + 'pat_f1_' + nm] = round(2 * tp / max(1, 2 * tp + fp + fn), 3)
    root = sp['key']['root'] if 'key' in sp else 0
    res.update({pre + k: v for k, v in note_match(sp['bass'], got['bass'], root, 'bass', n).items()})
    res.update({pre + k: v for k, v in note_match(sp['lead'], got['lead'], root, 'lead', n).items()})
    return res


def events_struct(ev, bpm, nbars):
    """события движка (TSL.lastEvents) -> та же структура, что у анализа: шаги 1/16 по тактам, ноты баса/лида"""
    spb = 240 / bpm; sd = spb / 16
    bars = [{'k': [0] * 16, 's': [0] * 16, 'h': [0] * 16, 'p': [0] * 16} for _ in range(nbars)]
    def put(lst, key):
        for e in lst or []:
            st = int(round(e[0] / sd)); b = st // 16
            if 0 <= b < nbars: bars[b][key][st % 16] = 1
    put(ev.get('kick'), 'k'); put(ev.get('snare'), 's'); put(ev.get('hat'), 'h'); put(ev.get('perc'), 'p')
    def notes(lst):
        out = [[] for _ in range(nbars)]
        for e in lst or []:
            st = int(round(e[0] / sd)); b = st // 16
            if 0 <= b < nbars: out[b].append({'s': st % 16, 'd': max(1, min(16 - st % 16, int(round(e[1] / sd)))), 'm': int(round(e[2]))})
        return out
    return {'bars': bars, 'bass': notes(ev.get('b808')), 'lead': notes(ev.get('lead')), 'key': {'root': 0}}


def note_match(refb, gotb, root, label, n):
    tp = 0; nr = 0; tpc = 0; ng = 0
    for b in range(n):
        R = refb[b]; G = gotb[b] if b < len(gotb) else []
        nr += len(R); ng += len(G)
        used = set()
        for r in R:
            for i, g in enumerate(G):
                if i in used: continue
                if abs(r['s'] - g['s']) <= 1 and (int(r['m']) - int(g['m'])) % 12 == 0:
                    tp += 1; used.add(i); break
        # шаг ±1 и тот же pc (с учётом октавы не требуем); доля ref-нот попавших
    # по шагам: доля шагов-звучаний с тем же pc (покрытие)
    ref_steps = {}; got_steps = {}
    for b in range(n):
        for r in refb[b]:
            for q in range(r['d']):
                if r['s'] + q < 16: ref_steps[(b, r['s'] + q)] = int(r['m']) % 12
        for g in (gotb[b] if b < len(gotb) else []):
            for q in range(g['d']):
                if g['s'] + q < 16: got_steps[(b, g['s'] + q)] = int(g['m']) % 12
    same = sum(1 for k, v in ref_steps.items() if got_steps.get(k) == v); sounding = sum(1 for k in ref_steps)
    return {label + '_notes_ref': nr, label + '_notes_got': ng, label + '_note_recall': round(tp / max(1, nr), 3), label + '_step_pc_match': round(same / max(1, sounding), 3),
            label + '_pc_hist_corr': round(pc_hist_corr(refb, gotb, n), 3)}


def pc_hist_corr(refb, gotb, n):
    a = np.zeros(12); b = np.zeros(12)
    for i in range(n):
        for r in refb[i]: a[int(r['m']) % 12] += r['d']
        for g in (gotb[i] if i < len(gotb) else []): b[int(g['m']) % 12] += g['d']
    if a.std() == 0 or b.std() == 0: return 0.0
    return float(np.corrcoef(a, b)[0, 1])


def motif_cmp(motif, got_lead, root, n):
    if not motif: return None
    seq_ref = [(x['b'], x['s'], x['pc']) for x in sorted(motif['notes'], key=lambda q: (q['b'], q['s']))]
    L = motif['bars']
    best = 0; ba = None
    # интервальная последовательность ступеней: сравниваем окно в получившемся leads по Jaccard на (бар,шаг,pc), лучшее окно
    for a in range(0, n - L + 1):
        w = set((b - a, s, int((m - root) % 12)) for b in range(a, a + L) for (s, m) in [(x['s'], x['m']) for x in (got_lead[b] if b < len(got_lead) else [])])
        r = set(seq_ref)
        j = len(w & r) / max(1, len(w | r))
        if j > best: best = j; ba = a
    import difflib
    ref_iv = [seq_ref[i + 1][2] - seq_ref[i][2] for i in range(len(seq_ref) - 1)]
    got_notes = []
    if ba is not None:
        got_notes = [int((x['m'] - root) % 12) for b in range(ba, ba + L) for x in sorted(got_lead[b] if b < len(got_lead) else [], key=lambda q: q['s'])]
    got_iv = [got_notes[i + 1] - got_notes[i] for i in range(len(got_notes) - 1)]
    ivc = difflib.SequenceMatcher(None, [x % 12 for x in ref_iv], [x % 12 for x in got_iv]).ratio() if ref_iv and got_iv else 0.0
    return {'jaccard_best_window': round(best, 3), 'window_start': ba, 'interval_seq_ratio': round(ivc, 3), 'ref_notes': len(seq_ref), 'got_notes': len(got_notes)}


def analyze_for_compare(path, dur, t0, bpm=None, fwd=False):
    """упрощённый разбор рендера/референса для сравнения: те же детекторы, но сетка задана (bpm, t0=начало такта 0)"""
    # используем analyze() на обрезке, но с заданной сеткой: делаем через внутреннюю функцию с override
    return analyze_grid(path, dur, t0, bpm)


def analyze_grid(path, dur, t0, bpm):
    import librosa
    from scipy.signal import butter, sosfilt
    if bpm is None:
        # у референса bpm берётся из спека (передаётся вызовом compare через globals)
        bpm = _REF_BPM[0]
    Y = load(path, None)
    sr = SR
    s0 = int(max(0, t0) * sr)
    Y = Y[:, s0:s0 + int(dur * sr)]
    y = Y.mean(0); D = len(y) / sr
    spb = 60 / bpm * 4; sd = spb / 16
    fr = sr / HOP
    nbars = int(np.floor(D / spb + .15))
    S = np.abs(librosa.stft(y, n_fft=2048, hop_length=HOP)) ** 2
    f = librosa.fft_frequencies(sr=sr, n_fft=2048)
    # фаза сетки в рендере: смещение онсет-огибающей относительно нулевой сетки
    oenv = librosa.onset.onset_strength(y=y, sr=sr, hop_length=HOP, aggregate=np.median)
    sc = []
    for off in np.arange(-.12, .1201, .004):
        idx = np.round((off + np.arange(0, D, spb / 4)) * fr).astype(int); idx = idx[(idx >= 0) & (idx < len(oenv))]
        w = np.where(np.arange(len(idx)) % 4 == 0, 1.0, .45)
        sc.append(((oenv[idx] * w).sum() / max(1, len(idx)), off))
    phase_off = max(sc)[1]
    loud = []
    for b in range(nbars):
        sg = y[int(b * spb * sr):int((b + 1) * spb * sr)]
        loud.append(float(kweight_db(sg if len(sg) > 100 else np.zeros(100), sr, len(sg) if len(sg) > 100 else 100)[0]))
    loud = np.array(loud); mxdb = loud.max(); loudr = [round(float(x - mxdb), 1) for x in loud]
    bars_pat = drum_steps(S, f, 0.0, spb, nbars, fr)
    tr, mxv, hs = cqt_track(sosfilt(butter(4, 250 / (sr / 2), 'low', output='sos'), y), sr, 'C1', 36, 24, 50, rel_db=24, mf=7, fscale=.7)
    bass = merge_same(notes_from_track(tr, hs, 0.0, spb, nbars, 1))
    yh = librosa.effects.harmonic(y, margin=2.0)
    tr2, mx2, hs2 = cqt_track(sosfilt(butter(4, 160 / (sr / 2), 'high', output='sos'), yh), sr, 'C3', 60, 52, 92, rel_db=10, mf=5, fscale=1.0)
    lead = merge_same(notes_from_track(tr2, hs2, 0.0, spb, nbars, 1))
    bb = [[] for _ in range(nbars)]; ll = [[] for _ in range(nbars)]
    for n in split_to_bars(bass): bb[n['bar']].append({'s': n['s'], 'd': n['d'], 'm': int(n['m'])})
    for n in split_to_bars(lead): ll[n['bar']].append({'s': n['s'], 'd': n['d'], 'm': int(n['m'])})
    ks, _ = key_of(y, sr, bass)
    cen = librosa.feature.spectral_centroid(y=y, sr=sr, n_fft=2048, hop_length=HOP)[0]
    Sall = S.mean(1); tot = Sall.sum()
    bands = [round(float(10 * np.log10(Sall[(f >= lo) & (f < hi)].sum() / tot + 1e-12)), 1) for lo, hi in BANDS]
    mid = Y.mean(0); side = (Y[0] - Y[-1]) / 2 if Y.shape[0] > 1 else np.zeros_like(mid)
    # LUFS/TP/клипы по оригинальному файлу
    import soundfile as sf, pyloudnorm as pln
    x, sr0 = sf.read(path); x = x[int(max(0, t0) * sr0):int((max(0, t0) + dur) * sr0)]
    lufs = float(pln.Meter(sr0).integrated_loudness(x if x.ndim > 1 else x[:, None] if False else x))
    from scipy.signal import resample_poly
    xm = x if x.ndim == 1 else x.T
    tp = float(20 * np.log10(np.abs(resample_poly(xm, 4, 1, axis=-1)).max() + 1e-9))
    clips = int((np.abs(x) >= .999).sum())
    return {'bpm': bpm, 'phase_off': round(float(phase_off), 3), 'key': [int(ks[0][1]), ks[0][2]], 'loud': loudr, 'bars': bars_pat, 'bass': bb, 'lead': ll, 'centroid': round(float(cen.mean()), 1), 'bands': bands,
            'width_db': round(float(10 * np.log10((side ** 2).mean() / ((mid ** 2).mean() + 1e-12) + 1e-12)), 1), 'lufs': round(lufs, 1), 'tp': round(tp, 1), 'clips': clips}


_REF_BPM = [99.4]


def main():
    ap = argparse.ArgumentParser(); sub = ap.add_subparsers(dest='cmd')
    a = sub.add_parser('analyze'); a.add_argument('ref'); a.add_argument('--out', required=True); a.add_argument('--dur', type=float); a.add_argument('--root', type=int, help='принудительная тоника (pc), напр. 7=G'); a.add_argument('--mode', default='minor')
    r = sub.add_parser('render'); r.add_argument('spec'); r.add_argument('--out', required=True); r.add_argument('--seed', type=int, default=1); r.add_argument('--k', type=float); r.add_argument('--bank'); r.add_argument('--ubm', default='only'); r.add_argument('--prompt'); r.add_argument('--name', default='v')
    c = sub.add_parser('compare'); c.add_argument('ref'); c.add_argument('spec'); c.add_argument('got'); c.add_argument('--json')
    A = ap.parse_args()
    if A.cmd == 'analyze':
        sp = analyze(A.ref, A.dur, key=(A.root, A.mode) if A.root is not None else None); json.dump(sp, open(A.out, 'w'), separators=(',', ':'))
        print(json.dumps({k: sp[k] for k in ('bpm', 'phase', 'nbars', 'key', 'secs', 'diag')}, ensure_ascii=False)[:1500])
    elif A.cmd == 'render':
        render(A.spec, A.out, A.seed, A.k, A.bank, A.ubm, A.prompt, A.name)
    elif A.cmd == 'compare':
        sp = json.load(open(A.spec)); _REF_BPM[0] = sp['bpm']
        got = A.got if A.got.endswith(('.mp3', '.wav')) else os.path.join(A.got, 'v.wav')
        evs = None
        ip = os.path.splitext(got)[0] + '_info.json'
        if os.path.exists(ip): evs = events_struct(json.load(open(ip))['ev'], sp['bpm'], sp['nbars'])
        res = compare(A.ref, sp, got, ev_struct=evs, out_json=A.json); print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
