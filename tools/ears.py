#!/usr/bin/env python3
"""Объективные «уши» без Gemini и секретов: замеры по стемам трека.
usage: ears.py <папка> [--out ears.json]
Папка: track_s*.mp3 и st/s*_vox_raw.mp3|vox_fx.mp3|beat.mp3|info.json (результат tracktest, расшифрованный).
Метрики: STOI/ESTOI голос↔микс (общий и по секциям), маскировка голоса битом по 8 полосам, искажения голоса (клиппинг, crest,
плоскость спектра, ВЧ 6–12 кГц, ZCR: fx vs raw), развитие бита (самоподобие по тактам, новизна на границах секций, хук≠куплет),
совпадение с промптом (из info.json), опц. ASR (faster-whisper tiny.en) vs текст из info.json.
Если pystoi нет — запасная реализация на numpy/scipy (stoi_fallback: упрощённый STOI на 1/3-октавных полосах, помечается в 'notes')."""
import sys, os, re, json, glob, subprocess, tempfile
import numpy as np

SR = 16000
NOTES = []


def load(p, sr):
    try:
        import librosa
        y, _ = librosa.load(p, sr=sr, mono=True)
        return y.astype(np.float64)
    except Exception:
        t = tempfile.mktemp(suffix='.raw')
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', p, '-ac', '1', '-ar', str(sr), '-f', 'f32le', t], check=True)
        y = np.fromfile(t, np.float32).astype(np.float64); os.remove(t); return y


def stoi_fallback(x, y, fs=SR):
    """упрощённый STOI: 15 третьоктавных полос, окна 384 мс, корреляция огибающих"""
    from scipy.signal import stft
    f, _, X = stft(x, fs, nperseg=512, noverlap=256); _, _, Y = stft(y, fs, nperseg=512, noverlap=256)
    cf = 150 * 2 ** (np.arange(15) / 3.0); ed = np.sqrt(cf[:-1] * cf[1:]); ed = np.concatenate([[cf[0] / 2 ** (1 / 6)], ed, [cf[-1] * 2 ** (1 / 6)]])
    ex, ey = [], []
    for i in range(15):
        m = (f >= ed[i]) & (f < ed[i + 1])
        if m.any(): ex.append(np.sqrt((np.abs(X[m]) ** 2).sum(0))); ey.append(np.sqrt((np.abs(Y[m]) ** 2).sum(0)))
    ex, ey = np.array(ex), np.array(ey); N = 48; sc = []
    for j in range(0, ex.shape[1] - N, N // 2):
        a, b = ex[:, j:j + N], ey[:, j:j + N]
        if a.std() < 1e-6: continue
        for i in range(a.shape[0]):
            aa, bb = a[i] - a[i].mean(), b[i] - b[i].mean(); d = np.linalg.norm(aa) * np.linalg.norm(bb)
            if d > 1e-9: sc.append(float((aa * bb).sum() / d))
    return float(np.mean(sc)) if sc else float('nan')


def stoi_pair(c, d):
    n = min(len(c), len(d)); c, d = c[:n], d[:n]
    if n < SR * 2: return None
    try:
        from pystoi import stoi
        return float(stoi(c, d, SR, extended=False)), float(stoi(c, d, SR, extended=True))
    except Exception:
        if 'stoi_fallback' not in NOTES: NOTES.append('stoi_fallback')
        v = stoi_fallback(c, d); return v, v


def sections_of(info, bpm, total):
    """[(имя, t0, t1)] из info['form'] (разные форматы), иначе по 8 тактов"""
    bar = 4 * 60.0 / bpm; out = []; t = 0.0
    form = info.get('form') or info.get('sections') or []
    items = []
    if isinstance(form, str):
        N = dict(i='intro', v='verse', h='hook', b='break', o='outro')
        form = [(N.get(m.group(1)[0].lower(), m.group(1)), float(m.group(2))) for m in re.finditer(r'([A-Za-z]+)(\d+)', form)]
    for x in form if isinstance(form, list) else []:
        if isinstance(x, dict): items.append((str(x.get('name', 'sec')), float(x.get('bars', 8))))
        elif isinstance(x, (list, tuple)) and len(x) >= 2 and isinstance(x[1], (int, float)): items.append((str(x[0]), float(x[1])))
        elif isinstance(x, str):
            m = re.match(r'([^\d:x*]+)\D*(\d+)', x)
            if m: items.append((m.group(1).strip(), float(m.group(2))))
    if not items:
        NOTES.append('sections_default_8bars'); n = int(total // (8 * bar)) + 1; items = [('s%d' % i, 8.0) for i in range(n)]
    for nm, b in items:
        if t >= total: break
        out.append((nm, t, min(total, t + b * bar))); t += b * bar
    return out


def bands_db(y, sr, nb=8):
    import librosa
    S = librosa.feature.melspectrogram(y=y, sr=sr, n_fft=2048, hop_length=512, n_mels=nb, fmin=80, fmax=min(12000, sr / 2 - 1), power=2.0)
    return S


def masking(vox, beat, sr):
    import librosa
    n = min(len(vox), len(beat)); vox, beat = vox[:n], beat[:n]
    Sv, Sb = bands_db(vox, sr), bands_db(beat, sr); T = min(Sv.shape[1], Sb.shape[1]); Sv, Sb = Sv[:, :T], Sb[:, :T]
    e = Sv.sum(0); act = e > e.max() * 10 ** (-35 / 10)
    if act.sum() < 20: return None
    dv = 10 * np.log10(Sv[:, act].mean(1) + 1e-12); db = 10 * np.log10(Sb[:, act].mean(1) + 1e-12)
    fc = librosa.mel_frequencies(10, fmin=80, fmax=min(12000, sr / 2 - 1))
    diff = dv - db
    tot = 10 * np.log10(Sv[:, act].sum(1).mean() + 1e-12) - 10 * np.log10(Sb[:, act].sum(1).mean() + 1e-12)
    weights = Sv[:, act].mean(1) / Sv[:, act].mean(1).sum()
    return dict(voice_over_beat_dB=round(float(tot), 1), band_hz=[int(fc[i]) for i in range(8)], band_diff_dB=[round(float(x), 1) for x in diff],
                masked_bands_hz=[int(fc[i]) for i in range(8) if diff[i] <= 3.0 and weights[i] > 0.04], active_frac=round(float(act.mean()), 2))


def distortion(y, sr):
    import librosa
    y = y / (np.abs(y).max() + 1e-9) if np.abs(y).max() > 1.5 else y
    rms = np.sqrt((y ** 2).mean()) + 1e-12; S = np.abs(librosa.stft(y, n_fft=2048, hop_length=512)) ** 2
    f = librosa.fft_frequencies(sr=sr, n_fft=2048); e = S.sum(1)
    act = S.sum(0) > S.sum(0).max() * 1e-3
    fl = librosa.feature.spectral_flatness(S=np.sqrt(S[:, act]) if act.any() else np.sqrt(S)).mean()
    hf = e[(f >= 6000) & (f <= 12000)].sum() / (e.sum() + 1e-12)
    zcr = librosa.feature.zero_crossing_rate(y, frame_length=1024, hop_length=512)[0]
    return dict(clip=int((np.abs(y) >= 0.999).sum()), crest_dB=round(float(20 * np.log10(np.abs(y).max() / rms)), 1), flat=round(float(fl), 4),
                hf_6_12k=round(float(hf), 4), zcr=round(float(zcr[act[:len(zcr)]].mean() if act.any() else zcr.mean()), 4))


def development(beat, sr, bpm, secs):
    import librosa
    bar = int(round(4 * 60.0 / bpm * sr)); nb = len(beat) // bar
    if nb < 6: return None
    F = []
    for i in range(nb):
        s = beat[i * bar:(i + 1) * bar]
        mf = librosa.feature.mfcc(y=s, sr=sr, n_mfcc=13).mean(1); ch = librosa.feature.chroma_stft(y=s, sr=sr).mean(1)
        F.append(np.concatenate([mf, ch * 4]))
    F = np.array(F); Z = (F - F.mean(0)) / (F.std(0) + 1e-6)
    D = np.sqrt(((Z[:, None] - Z[None]) ** 2).mean(-1)); Sm = np.exp(-D); off = Sm[~np.eye(nb, dtype=bool)]
    nov = []
    for nm, t0, t1 in secs[1:]:
        b = int(round(t0 / (bar / sr)))
        if 2 <= b <= nb - 2: nov.append(round(float(1 - np.exp(-np.sqrt(((Z[b - 2:b].mean(0) - Z[b:b + 2].mean(0)) ** 2).mean()))), 2))
    def sec_mean(name):
        v = [Z[int(t0 / (bar / sr)):max(int(t0 / (bar / sr)) + 1, int(t1 / (bar / sr)))] for n, t0, t1 in secs if n.lower().startswith(name)]
        v = [x for x in v if len(x)]; return np.concatenate(v).mean(0) if v else None
    h, v = sec_mean('hook'), sec_mean('verse')
    hv = round(float(1 - np.exp(-np.sqrt(((h - v) ** 2).mean()))), 2) if h is not None and v is not None else None
    ms = round(float(off.mean()), 2)
    return dict(self_sim=ms, boundary_novelty=nov, hook_vs_verse=hv, flat=bool(ms > 0.62 or (hv is not None and hv < 0.15)), bars=nb)


def asr_overlap(vox16, lyrics):
    try:
        from faster_whisper import WhisperModel
        m = WhisperModel('tiny.en', device='cpu', compute_type='int8')
        t = tempfile.mktemp(suffix='.wav'); import soundfile as sf; sf.write(t, vox16.astype(np.float32), SR)
        segs, _ = m.transcribe(t, language='en', vad_filter=True); txt = ' '.join(s.text for s in segs); os.remove(t)
    except Exception:
        return None
    w = lambda s: re.findall(r"[a-z']+", s.lower())
    a, b = set(w(txt)), set(w(re.sub(r'\[[^\]]*\]', ' ', lyrics)))
    return dict(heard_words=len(w(txt)), overlap=round(len(a & b) / max(1, len(b)), 2), heard=txt[:120]) if b else None


def analyse(d, seed):
    st = os.path.join(d, 'st') if os.path.isdir(os.path.join(d, 'st')) else d; P = lambda n: os.path.join(st, 's%s_%s' % (seed, n))
    mixp = os.path.join(d, 'track_s%s.mp3' % seed); info = {}
    if os.path.exists(P('info.json')): info = json.load(open(P('info.json')))
    R = dict(seed=seed)
    bpm = float(info.get('bpm') or 140)
    if not (os.path.exists(mixp) and os.path.exists(P('vox_fx.mp3'))): return dict(R, error='нет файлов')
    mix, vfx = load(mixp, SR), load(P('vox_fx.mp3'), SR); total = len(mix) / SR
    secs = sections_of(info, bpm, total); R['dur'] = round(total, 1); R['bpm'] = bpm
    try:
        r = stoi_pair(vfx, mix)
        if r:
            R['stoi'] = round(r[0], 2); R['estoi'] = round(r[1], 2); ps = []
            for nm, t0, t1 in secs:
                q = stoi_pair(vfx[int(t0 * SR):int(t1 * SR)], mix[int(t0 * SR):int(t1 * SR)])
                if q and np.abs(vfx[int(t0 * SR):int(t1 * SR)]).max() > 0.02: ps.append([nm, round(q[0], 2)])
            R['stoi_sec'] = ps
    except Exception as e: R['stoi_err'] = str(e)[:80]
    try:
        v44, b44 = load(P('vox_fx.mp3'), 44100), load(P('beat.mp3'), 44100)
        R['masking'] = masking(v44, b44, 44100)
        R['dist_fx'] = distortion(v44, 44100)
        if os.path.exists(P('vox_raw.mp3')): R['dist_raw'] = distortion(load(P('vox_raw.mp3'), 44100), 44100)
        R['dev'] = development(b44, 44100, bpm, secs)
    except Exception as e: R['err'] = str(e)[:120]
    pm = info.get('prompt_match'); R['prompt_match'] = pm if pm else None
    vx = info.get('vox') if isinstance(info.get('vox'), dict) else {}
    lyr = info.get('lyrics') or vx.get('lyrics')
    if lyr and not os.environ.get('EARS_NO_ASR'):
        a = asr_overlap(vfx, lyr)
        if a: R['asr'] = a
    return R


def summary(R):
    if R.get('error'): return ['s%s: %s' % (R['seed'], R['error'])]
    L = []; m = R.get('masking') or {}; dv = R.get('dev') or {}; fx, rw = R.get('dist_fx') or {}, R.get('dist_raw') or {}
    L.append('s%s (%.0f с, %g bpm): разборчивость STOI %s / ESTOI %s%s' % (R['seed'], R['dur'], R['bpm'], R.get('stoi'), R.get('estoi'),
             ' — СЛАБО' if (R.get('estoi') or 1) < 0.45 else ''))
    ps = R.get('stoi_sec') or []
    if ps: L.append('  по секциям: ' + ', '.join('%s %.2f' % (n, v) for n, v in ps))
    if m: L.append('  голос над битом %+.1f дБ; замаскированы полосы (Гц): %s' % (m['voice_over_beat_dB'], m['masked_bands_hz'] or 'нет'))
    if fx: L.append('  голос fx/raw: клиппинг %s/%s, crest %s/%s дБ, ВЧ 6–12к %s/%s, плоскость %s/%s, ZCR %s/%s' % (fx['clip'], rw.get('clip'), fx['crest_dB'], rw.get('crest_dB'), fx['hf_6_12k'], rw.get('hf_6_12k'), fx['flat'], rw.get('flat'), fx['zcr'], rw.get('zcr')))
    if dv: L.append('  развитие бита: самоподобие %s, новизна на стыках %s, хук≠куплет %s%s' % (dv['self_sim'], dv['boundary_novelty'], dv['hook_vs_verse'], ' — ПЛОСКО' if dv['flat'] else ''))
    pm = R.get('prompt_match'); a = R.get('asr')
    L.append('  промпт: %s; ASR: %s' % (json.dumps(pm, ensure_ascii=False)[:100] if pm else '—', ('слов %d, совпало %.0f%% текста' % (a['heard_words'], a['overlap'] * 100)) if a else 'нет'))
    return L


def main():
    a = sys.argv[1:]; out = None
    if '--out' in a: i = a.index('--out'); out = a[i + 1]; del a[i:i + 2]
    d = a[0] if a else '.'
    seeds = sorted({re.search(r'track_s(\d+)\.mp3', f).group(1) for f in glob.glob(os.path.join(d, 'track_s*.mp3'))})
    res = []
    for s in seeds:
        try: res.append(analyse(d, s))
        except Exception as e: res.append(dict(seed=s, error=str(e)[:150]))
    J = dict(tracks=res, notes=NOTES)
    print(json.dumps(J, ensure_ascii=False)); print()
    lines = [l for r in res for l in summary(r)]
    if NOTES: lines.append('заметки: ' + ', '.join(NOTES))
    print('\n'.join(lines))
    if out:
        json.dump(J, open(out, 'w'), ensure_ascii=False, indent=1); open(re.sub(r'\.json$', '', out) + '.md', 'w').write('\n'.join(lines) + '\n')


if __name__ == '__main__': main()
