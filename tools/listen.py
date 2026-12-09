#!/usr/bin/env python3
"""«Слушатель»: короткий отчёт «как слышит человек» по аудиофайлу (для ИИ без ушей). Только метрики, не вкус.
  python3 tools/listen.py mix.mp3 [--voice vox_dry.mp3] [--music beat.mp3] [--text lines.txt --block "VERSE 1"] [--lang ru|en]
                          [--model base|small] [--solo-voice] [--no-asr] [--json out.json]
  --solo-voice : сам файл — сухой голос (без музыки): ритм/спектр музыки не меряются, добавляются слог/с и F0.
  Работает без стемов и без текста (тогда ASR только показывает, что услышал). Зависимости: numpy scipy librosa soundfile ffmpeg;
  ASR — tools/asr_meter.py (sherpa-onnx + Whisper, модели в $ASR_MODELS=/root/asr_models)."""
import sys, os, re, json, argparse, subprocess, tempfile, warnings
import numpy as np, soundfile as sf
warnings.filterwarnings('ignore')
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
SR = 44100
OK, WARN, BAD = 0, 1, 2
MARK = ['ок', '!', 'ПЛОХО']
R = {}          # машинный отчёт
FIND = []       # (категория, строка, серьёзность)
TIPS = []       # (серьёзность, текст)

def add(cat, text, sev=OK): FIND.append((cat, text, sev))
def tip(sev, text):
    if sev > OK: TIPS.append((sev, text))
def db(x): return 20 * np.log10(max(float(x), 1e-12))
def pdb(x): return 10 * np.log10(max(float(x), 1e-20))

def load(path):
    out = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-f', 'f32le', '-ac', '2', '-ar', str(SR), '-'], capture_output=True).stdout
    if not out: sys.exit(f'не читается: {path}')
    return np.frombuffer(out, np.float32).reshape(-1, 2).T.copy()

def num(s):
    return -99.0 if s is None or 'inf' in s else float(s)
def ebur(x):
    with tempfile.NamedTemporaryFile(suffix='.wav') as f:
        sf.write(f.name, x.T, SR, subtype='FLOAT')
        r = subprocess.run(['ffmpeg', '-nostats', '-i', f.name, '-af', 'ebur128=peak=true', '-f', 'null', '-'], capture_output=True, text=True).stderr
    s = r[r.rfind('Summary:'):]
    g = lambda p: (re.search(p, s) or [None, None])[1]
    return num(g(r'I:\s+(-?[\d.]+|-?inf) LUFS')), num(g(r'LRA:\s+([\d.]+|-?inf) LU')), num(g(r'Peak:\s+(-?[\d.]+|-?inf) dBFS'))

def half(x):
    from scipy.signal import resample_poly
    return resample_poly(x, 1, 2).astype(np.float32)

# допуски (дБ к суммарной мощности 20–20к) — эвристика по нашим рэп/фонк-миксам, не по корпусу; ориентир, не истина
BANDS = [('суб 20-60', 20, 60, (-16, -6)), ('бас 60-150', 60, 150, (-9, -2.5)), ('низ-сер 150-400', 150, 400, (-12, -4)),
         ('середина 0.4-2к', 400, 2000, (-9.5, -3)), ('присутствие 2-5к', 2000, 5000, (-17, -9)), ('верх 5-10к', 5000, 10000, (-24, -14)),
         ('воздух 10-20к', 10000, 20000, (-35, -20))]

def band_levels(mono):
    from scipy.signal import welch
    f, p = welch(mono, SR, nperseg=8192)
    m = (f >= 20) & (f < 20000); tot = p[m].sum()
    return {n: pdb(p[(f >= a) & (f < b)].sum() / tot) for n, a, b, _ in BANDS}, f, p

def stft_band_db(x, f1, f2, n=2048, hop=1024):
    import librosa
    S = np.abs(librosa.stft(x, n_fft=n, hop_length=hop)) ** 2
    fr = librosa.fft_frequencies(sr=SR, n_fft=n); m = (fr >= f1) & (fr < f2)
    return 10 * np.log10(S[m].sum(0) + 1e-12)

# ---------------------------------------------------------------- 1. громкость
def loudness(x, solo):
    I, LRA, TP = ebur(x)
    mono = x.mean(0); pk = float(np.abs(x).max()); rms = float(np.sqrt((x ** 2).mean()))
    crest = db(pk) - db(rms)
    nclip = int(((np.abs(x) >= .999).any(0)).sum())
    runs = int(np.sum(np.diff(np.r_[0, (np.abs(x).max(0) >= .99).astype(np.int8), 0]) == 1))
    R['loudness'] = dict(lufs=I, lra=LRA, true_peak=TP, crest=crest, clip_samples=nclip, clip_runs=runs)
    if solo:
        add('громкость', f'голос {I:.1f} LUFS, пик {TP:.1f} dBTP, крест {crest:.1f} дБ, LRA {LRA:.1f} LU', OK if TP < -0.3 else WARN)
        return
    sev = OK; w = 'громко как надо'
    if I < -14: sev, w = WARN, 'тихо'; tip(WARN, f'громкость {I:.1f} LUFS — поднять на ~{-10 - I:.0f} LU (цель −11…−9)')
    elif I > -7: sev, w = WARN, 'слишком громко'; tip(WARN, f'громкость {I:.1f} LUFS — убавить на ~{I + 9:.0f} LU')
    elif I > -8: w = 'очень громко'
    elif I < -12: w = 'тише среднего'
    if TP > -0.3: sev = max(sev, BAD if TP > 0.3 else WARN); w += ', потолок выше −0,3 dBTP'; tip(sev, f'true peak {TP:+.1f} dBTP — потолок −1 dBTP (мп3-перегруз)')
    add('громкость', f'{I:.1f} LUFS, TP {TP:+.1f} dBTP — {w}', sev)
    cs, cw = OK, 'живая'
    if crest < 7: cs, cw = BAD, 'раздавлено лимитером'; tip(BAD, f'крест-фактор {crest:.1f} дБ — мастер раздавлен, ослабить лимитер/сатурацию на 2–3 дБ')
    elif crest < 9: cs, cw = WARN, 'плотно'
    elif crest > 16: cs, cw = WARN, 'слишком пиковая'
    ds, dw = OK, 'нормальная'
    short = x.shape[1] / SR < 40
    if short: dw = 'клип короткий, для LRA мало'
    elif LRA < 2: ds, dw = WARN, 'плоская'
    elif LRA > 10: ds, dw = WARN, 'скачет по громкости'
    add('громкость', f'крест {crest:.1f} дБ ({cw}), LRA {LRA:.1f} LU ({dw}); клип-сэмплов {nclip}' + (' — клиппинг!' if runs > 3 else ''), max(cs, ds, BAD if runs > 3 else OK))
    if runs > 3: tip(BAD, f'клиппинг: {runs} участков ≥0,99 FS — снизить входной уровень лимитера')

# ---------------------------------------------------------------- 2. спектр
def spectrum(x, solo):
    mono = x.mean(0); lv, f, p = band_levels(mono)
    cen = float((f * p).sum() / p.sum())
    R['spectrum'] = dict(bands_db_vs_total={k: round(v, 1) for k, v in lv.items()}, centroid_hz=cen)
    if solo:
        lm = pdb(p[(f >= 150) & (f < 400)].sum()) - pdb(p[(f >= 1000) & (f < 4000)].sum())
        R['spectrum']['lowmid_vs_1_4k_db'] = lm
        w, s = 'ровный', OK
        if lm > 16: w, s = 'бубнит (много 150–400 Гц)', WARN; tip(WARN, 'сухой голос: срез 200–350 Гц −2…−3 дБ')
        elif lm < 3: w, s = 'тонкий/резкий', WARN
        add('тон', f'голос: центроид {cen:.0f} Гц, 150–400 Гц к 1–4 кГц {lm:+.0f} дБ — {w}', s); return
    ws = []; sev = OK
    L = lambda n: lv[[b[0] for b in BANDS][n]]; rng = lambda n: BANDS[n][3]
    low = pdb(10 ** (L(0) / 10) + 10 ** (L(1) / 10)); hi_ = pdb(10 ** (L(4) / 10) + 10 ** (L(5) / 10) + 10 ** (L(6) / 10))
    R['spectrum']['low_db'], R['spectrum']['high_db'] = low, hi_
    if L(4) < rng(4)[0] and L(5) < rng(5)[0]: ws.append('глухо (мало 2–10 кГц)'); sev = max(sev, WARN); tip(WARN, f'верх 2–10 кГц на {rng(4)[0] - L(4):.0f}+ дБ ниже нормы — полка +2…+3 дБ от 5 кГц / воздух')
    if L(5) > rng(5)[1] or L(6) > rng(6)[1]: ws.append('ярко/шипит (много 5–20 кГц)'); sev = max(sev, WARN); tip(WARN, 'верх 5–20 кГц выше нормы — срезать 8–10 кГц на 2–3 дБ, проверить хэты')
    if L(2) > rng(2)[1]: ws.append('бубнит (150–400 Гц)'); sev = max(sev, WARN); tip(WARN, f'муть 150–400 Гц на {L(2) - rng(2)[1]:.0f}+ дБ выше нормы — срез −2…−3 дБ на 250 Гц у музыки')
    if L(0) < rng(0)[0] and L(1) < rng(1)[0]: ws.append('тонко (мало баса)'); sev = max(sev, WARN); tip(WARN, 'мало баса/саба — поднять 808 на 2–3 дБ')
    if L(1) > rng(1)[1] + 1.5 and L(0) > rng(0)[1]: ws.append('бочка/808 забивают всё'); sev = max(sev, WARN); tip(WARN, '808/саб слишком доминируют — убавить на 2 дБ')
    if L(3) < rng(3)[0]: ws.append('провал середины 0,4–2 кГц'); sev = max(sev, WARN)
    if not ws: ws = ['тональный баланс в норме']
    add('тон', '; '.join(ws) + f' (центроид {cen:.0f} Гц; суб/бас/низ-сер/сер/прис/верх/возд = ' + '/'.join(f'{L(i):.0f}' for i in range(7)) + ' дБ к сумме)', sev)

# ---------------------------------------------------------------- 3. стерео
def stereo(x, solo):
    Lc, Rc = x; M, S = (Lc + Rc) / 2, (Lc - Rc) / 2
    rm, rs = np.sqrt((M ** 2).mean()), np.sqrt((S ** 2).mean())
    width = db(rs) - db(rm); corr = float(np.corrcoef(Lc, Rc)[0, 1]) if rm > 1e-9 else 1.0
    stereo_rms = np.sqrt(((Lc ** 2).mean() + (Rc ** 2).mean()) / 2); loss = db(stereo_rms) - db(rm)
    from scipy.signal import butter, sosfilt
    sos = butter(4, 120, 'low', fs=SR, output='sos'); bl, br = sosfilt(sos, Lc), sosfilt(sos, Rc)
    bcorr = float(np.corrcoef(bl, br)[0, 1]) if bl.std() > 1e-9 else 1.0
    R['stereo'] = dict(width_db=width, corr=corr, mono_loss_db=loss, bass_corr=bcorr)
    if rs < 1e-6: add('стерео', 'моно (L=R)', OK); return
    sev = OK; ws = []
    if width < -20: ws.append('почти моно'); sev = WARN if not solo else OK
    elif width > -4: ws.append('очень широко'); sev = WARN
    else: ws.append('ширина нормальная')
    if loss > 3: ws.append(f'в моно теряет {loss:.1f} дБ — фазы'); sev = max(sev, BAD if loss > 5 else WARN); tip(sev, f'моно-совместимость: −{loss:.1f} дБ при сложении — сузить стерео-FX/хорусы')
    if bcorr < .85 and not solo: ws.append(f'бас <120 Гц не в моно (корр {bcorr:.2f})'); sev = max(sev, WARN); tip(WARN, 'бас <120 Гц свести в моно (width 0 на низу)')
    add('стерео', f'S/M {width:.0f} дБ, корр {corr:.2f}, моно-потеря {loss:.1f} дБ — ' + ', '.join(ws), sev)

# ---------------------------------------------------------------- 4. ритм
def band_onsets(y, sr, f1, f2, hop):
    import librosa
    S = np.abs(librosa.stft(y, n_fft=2048, hop_length=hop)) ** 2
    fr = librosa.fft_frequencies(sr=sr, n_fft=2048); m = (fr >= f1) & (fr < f2)
    env = librosa.onset.onset_strength(S=librosa.power_to_db(S[m] + 1e-10), sr=sr, hop_length=hop)
    return librosa.onset.onset_detect(onset_envelope=env, sr=sr, hop_length=hop, units='time', wait=int(.08 * sr / hop)), env

def grid_fit(ts, step):
    ph = 2 * np.pi * (ts % step) / step; z = np.exp(1j * ph).mean()
    off = (np.angle(z) / (2 * np.pi) * step) % step
    return float(abs(z)), float(off)
def dev(ts, step, off): return ((ts - off + step / 2) % step) - step / 2

def rhythm(mono, bundle):
    import librosa
    y = half(mono); sr = SR // 2; hop = 128
    yh, yp = librosa.effects.hpss(y, margin=2.0)
    env = librosa.onset.onset_strength(y=yp, sr=sr, hop_length=hop)
    tempo, _ = librosa.beat.beat_track(onset_envelope=env, sr=sr, hop_length=hop, start_bpm=140, tightness=100)
    bpm0 = float(np.atleast_1d(tempo)[0])
    ons = librosa.onset.onset_detect(onset_envelope=env, sr=sr, hop_length=hop, units='time', wait=int(.04 * sr / hop))
    best = (-1, bpm0)
    for b in np.arange(bpm0 * .97, bpm0 * 1.03, .05):
        r, _ = grid_fit(ons, 60 / b / 4)
        if r > best[0]: best = (r, b)
    bpm = best[1]
    if bpm > 190: bpm /= 2
    if bpm < 60: bpm *= 2
    step = 60 / bpm / 4; Rr, off = grid_fit(ons, step)
    d = dev(ons, step, off); tol = min(.030, step / 4)
    frac = float((np.abs(d) < tol).mean()); chance = min(1., 2 * tol / step); idx = (frac - chance) / (1 - chance)
    mid = ons.max() / 2
    a, b = ons[ons < mid], ons[ons >= mid]
    drift = None
    if len(a) > 8 and len(b) > 8:
        _, o1 = grid_fit(a, step); _, o2 = grid_fit(b, step); drift = float(((o2 - o1 + step / 2) % step) - step / 2) * 1000
    ib = np.diff(ons);
    R['rhythm'] = dict(bpm=bpm, bpm_beat_track=bpm0, grid_frac=frac, grid_chance=chance, grid_index=idx, drift_ms=drift, n_onsets=int(len(ons)), median_dev_ms=float(np.median(np.abs(d)) * 1000))
    sev = OK; w = 'чётко по сетке 1/16'
    if idx < .3: sev, w = BAD, 'слабая привязка к сетке (плавает/свинг/нет сетки)'; tip(WARN, 'ритм плавает относительно сетки — проверить квантизацию/задержки (rb_offset) и темп')
    elif idx < .6: sev, w = WARN, 'сетка с отклонениями (свинг/живая)'
    ds = '' if drift is None else f', дрейф сетки {drift:+.0f} мс'
    if drift is not None and abs(drift) > 15: sev = max(sev, WARN); ds += ' — темп уезжает'; tip(WARN, f'темп уезжает: дрейф {drift:+.0f} мс между половинами трека')
    add('ритм', f'{bpm:.0f} bpm, на 1/16 ±{tol * 1000:.0f} мс {frac * 100:.0f}% онсетов (случайно {chance * 100:.0f}%, индекс {idx:.2f}){ds} — {w}', sev)
    bundle.update(y=y, yp=yp, sr=sr, step=step, off=off, bpm=bpm)

def perc_hits(y, yp, sr):
    k, _ = band_onsets(y, sr, 30, 150, 128); s, _ = band_onsets(yp, sr, 1500, 6000, 128)
    return k, s

def voice_rhythm(vox, bundle, hits):
    import librosa
    yv = half(vox); sr = SR // 2; hop = 256
    S = np.abs(librosa.stft(yv, n_fft=1024, hop_length=hop)) ** 2
    fr = librosa.fft_frequencies(sr=sr, n_fft=1024); m = (fr > 200) & (fr < 5000)
    env = librosa.onset.onset_strength(S=librosa.power_to_db(S[m] + 1e-10), sr=sr, hop_length=hop)
    ons = librosa.onset.onset_detect(onset_envelope=env, sr=sr, hop_length=hop, units='time', wait=int(.07 * sr / hop), delta=.15)
    dur = len(yv) / sr; rate = len(ons) / dur
    out = dict(onsets=int(len(ons)), per_sec=rate)
    if len(ons) > 3:
        ioi = np.diff(ons); out['ioi_cv'] = float(ioi.std() / ioi.mean())
    if bundle and len(ons):
        kick, snare = hits; hit = np.r_[kick, snare]
        dk = np.abs(ons[:, None] - hit[None]).min(1) if len(hit) else np.full(len(ons), 9.)
        fk = float((dk < .04).mean()); out['near_kick_snare_40ms'] = fk
        step, off = bundle['step'], bundle['off']
        dg = np.abs(dev(ons, step, off)); fg = float((dg < .04).mean()); ch = min(1., .08 / step)
        out['on_grid_40ms'] = fg; out['grid_chance'] = ch
        sev = OK; w = 'флоу посажен в сетку'
        if fg < ch + .1: sev, w = WARN, 'слоги почти не привязаны к сетке (читка «мимо» бита)'; tip(WARN, 'голос не по сетке — сдвинуть/подогнать слоги под 1/16 (stretch по границам слов)')
        elif fg < .6: sev, w = WARN, 'часть слогов мимо сетки'
        add('голос-ритм', f'{rate:.1f} слог/с; слоги на 1/16 ±40 мс {fg * 100:.0f}% (случайно {ch * 100:.0f}%), у кика/снейра {fk * 100:.0f}% — {w}', sev)
    else:
        add('голос-ритм', f'{rate:.1f} слог/с' + (f', IOI-вариативность {out.get("ioi_cv", 0):.2f}' if 'ioi_cv' in out else ''), OK)
    R['voice_rhythm'] = out

# ---------------------------------------------------------------- 5. голос vs музыка
def vox_vs_music(vox, mus):
    n = min(vox.shape[-1], mus.shape[-1]); v, m = vox[:n], mus[:n]
    Iv, _, _ = ebur(np.stack([v, v])); Im, _, _ = ebur(m if m.ndim == 2 else np.stack([m, m]))
    mm = m.mean(0) if m.ndim == 2 else m
    vb, mb = stft_band_db(v, 1000, 4000), stft_band_db(mm, 1000, 4000)
    vf, mf = stft_band_db(v, 80, 12000), stft_band_db(mm, 80, 12000)
    k = min(len(vb), len(mb)); vb, mb, vf, mf = vb[:k], mb[:k], vf[:k], mf[:k]
    act = vf > np.percentile(vf, 95) - 35
    out = dict(lu_voice=Iv, lu_music=Im, lu_diff=Iv - Im, active_frac=float(act.mean()))
    if act.sum() > 5:
        d = vb[act] - mb[act]; out['voice_minus_music_1_4k_db'] = float(np.median(d)); out['mask_frac'] = float((d < 3).mean())
        out['active_full_diff_db'] = float(np.median(vf[act] - mf[act]))
        if (~act).sum() > 10:
            out['music_dip_db'] = float(np.median(mb[act]) - np.median(mb[~act]))
    R['voice_vs_music'] = out
    med = out.get('voice_minus_music_1_4k_db'); mf_ = out.get('mask_frac')
    if med is None: add('голос/музыка', 'голос не найден в стеме', WARN); return
    sev, w = OK, 'голос читается над битом'
    if med < 0: sev, w = BAD, 'голос тонет в музыке'
    elif med < 3 or mf_ > .35: sev, w = WARN, 'голос частично маскируется музыкой'
    elif med > 12: sev, w = WARN, 'голос выпирает над битом (отдельно от микса)'
    dip = out.get('music_dip_db'); ds = f', музыка 1–4 кГц {dip:+.1f} дБ под голосом' if dip is not None else ''
    add('голос/музыка', f'голос−музыка {out["lu_diff"]:+.1f} LU (вся дорожка), в 1–4 кГц {med:+.1f} дБ, маскировка {mf_ * 100:.0f}% кадров{ds} — {w}', sev)
    if med < 3:
        x_ = min(6, max(1, 3 - med)); tip(sev, f'музыка 1–4 кГц −{x_:.0f} дБ (EQ/сайдчейн от голоса) или голос +{min(4, x_):.0f} LU')
    if dip is not None and dip > -1 and med < 6: tip(WARN, 'музыка не проседает под голосом — добавить динамический EQ/сайдчейн 1–4 кГц −3 дБ')
    if med > 12: tip(WARN, f'голос +{med:.0f} дБ над музыкой в 1–4 кГц — убавить голос на 2–3 LU, добавить ему ревер')

def vox_vs_music_blind(mono):
    import librosa
    y = half(mono); yh, yp = librosa.effects.hpss(y, margin=2.0)
    hp = pdb((yh ** 2).mean()) - pdb((yp ** 2).mean()); R['voice_vs_music_blind'] = dict(harm_minus_perc_db=hp)
    add('голос/музыка', f'без стемов: гармоническая часть {hp:+.1f} дБ к ударной (HPSS) — оценка грубая; стемы дадут точный баланс', OK)

# ---------------------------------------------------------------- 6. разборчивость
def read_text(path, block):
    t = open(path, encoding='utf-8').read() if os.path.exists(path) else path
    if block:
        m = re.search(r'===\s*' + re.escape(block) + r'\s*===\s*\n(.*?)(?=\n===|\Z)', t, re.S | re.I)
        if m: t = m.group(1)
    t = re.sub(r'\[[^\]]*\]', ' ', t)
    return ' '.join(l.strip() for l in t.splitlines() if l.strip() and not l.startswith('==='))

def asr(sig, lang, model, ref):
    import asr_meter as am
    n = len(sig); pos = 0; hyps = []; ch = 24 * SR
    while pos < n:
        end = min(n, pos + ch)
        if n - end > 3 * SR:
            w = sig[end - 5 * SR:end]; fr = np.array([np.sqrt((w[i:i + 4410] ** 2).mean()) for i in range(0, len(w) - 4410, 2205)]); end = end - 5 * SR + int(fr.argmin()) * 2205 + 2205
        seg = sig[pos:end]
        if np.sqrt((seg ** 2).mean()) > 1e-4: hyps.append(am.transcribe(seg, SR, lang, model))
        pos = end
    hyp = ' '.join(h for h in hyps if h)
    out = dict(hyp=hyp, words=len(hyp.split()))
    if ref:
        out['wer'] = am.wer(ref, hyp, lang)
        rw, hw = am.canon(ref, lang).split(), am.canon(hyp, lang).split(); pool = list(hw); hit = 0
        import difflib
        for w in rw:
            c = difflib.get_close_matches(w, pool, 1, .75)
            if c: hit += 1; pool.remove(c[0])
        out['found_frac'] = hit / max(1, len(rw)); out['ref_words'] = len(rw)
    R['asr'] = out
    if ref:
        wer_, ff = out['wer'], out['found_frac']
        sev, w = (OK, 'слова разборчивы') if wer_ <= .35 else ((WARN, 'местами неразборчиво') if wer_ <= .65 else (BAD, 'слов почти не разобрать'))
        add('разборчивость', f'Whisper {lang}: WER {wer_:.2f}, найдено слов {ff * 100:.0f}% из {out["ref_words"]} — {w}', sev)
        if sev: tip(sev, 'разборчивость низкая — убрать перегруз/автотюн-артефакты на голосе, поднять 2–4 кГц голоса, замедлить слоги')
    else:
        add('разборчивость', f'Whisper {lang} услышал {out["words"]} слов: «{hyp[:90]}{"…" if len(hyp) > 90 else ""}» (эталон не дан)', OK if out['words'] >= 3 else WARN)

# ---------------------------------------------------------------- 7. лишнее
def defects(x, solo, voice):
    mono = x.mean(0); res = {}
    sig = voice if voice is not None else mono
    from scipy.signal import butter, sosfilt
    # шипящие: 5–9 к против 1–4 к на активных кадрах
    hb, mb = stft_band_db(sig, 5000, 9000), stft_band_db(sig, 1000, 4000); f = stft_band_db(sig, 80, 12000)
    act = f > np.percentile(f, 95) - 30
    if act.sum() > 5:
        r = hb[act] - mb[act]; share = float((r > 6).mean()); p95 = float(np.percentile(r, 95)); res['sibilance'] = dict(p95_db=p95, share_over_6db=share)
        sev, w = OK, 'шипящие в норме'
        if (share > .12 or p95 > 12) and (voice is not None or solo): sev, w = WARN, 'шипящие резкие'; tip(WARN, 'де-эссер: срез 5–9 кГц на голосе −3…−5 дБ (шипящие выпирают)')
        add('лишнее', f'шипящие 5–9 к: p95 {p95:+.0f} дБ к 1–4 к, >6 дБ в {share * 100:.0f}% кадров ({"голос" if voice is not None or solo else "микс"}) — {w}', sev if (voice is not None or solo) else OK)
    # щелчки
    from scipy.ndimage import median_filter
    d2 = np.abs(np.diff(sig.astype(np.float64), 2))
    med = np.repeat(median_filter(d2[::4], size=int(.01 * SR / 4) + 1), 4)[:len(d2)] + 1e-4
    thr_abs = .1 if voice is None and not solo else .04   # в плотном миксе мелкие щелчки не отличить от транзиентов
    cand = np.where((d2 / med > 40) & (d2 > thr_abs))[0]
    ev = []
    for i in cand:
        if not ev or i - ev[-1] > int(.02 * SR): ev.append(int(i))
    res['clicks'] = dict(n=len(ev), per_min=len(ev) / (len(sig) / SR / 60), t=[round(e / SR, 2) for e in ev[:5]])
    pm = res['clicks']['per_min']; sev, w = OK, 'щелчков нет'
    if len(ev) > 0 and pm > 10: sev, w = WARN, 'есть щелчки на стыках'; tip(WARN, f'щелчки ({len(ev)}, у {res["clicks"]["t"][:3]} с) — кроссфейды 5–10 мс на стыках')
    elif len(ev): w = 'единичные щелчки/транзиенты'
    add('лишнее', f'щелчки: {len(ev)} ({pm:.0f}/мин){" в " + str(res["clicks"]["t"][:3]) + " с" if ev else ""} — {w}', sev)
    # тишина/обрывы, шум
    fr = int(.02 * SR); n = len(mono) // fr; e = 20 * np.log10(np.sqrt((mono[:n * fr].reshape(n, fr) ** 2).mean(1)) + 1e-9)
    thr = -60 if not solo else -55; sil = e < thr; gaps = []; i = 0
    while i < n:
        if sil[i]:
            j = i
            while j < n and sil[j]: j += 1
            if (j - i) * .02 > .5 and i > 15 and j < n - 15: gaps.append((i * .02, (j - i) * .02))
            i = j
        else: i += 1
    floor = float(np.percentile(e, 5)); res['gaps'] = [(round(a_, 2), round(b_, 2)) for a_, b_ in gaps]; res['noise_floor_dbfs'] = floor
    if solo:
        add('лишнее', f'паузы >0,5 с: {len(gaps)}; фон в паузах {floor:.0f} dBFS ' + ('— заметный шум' if floor > -50 else '— тихо'), WARN if floor > -50 else OK)
        if floor > -45: tip(WARN, f'шумовой фон голоса {floor:.0f} dBFS — шумодав/гейт')
    else:
        sev = BAD if gaps else OK
        add('лишнее', f'тишина/обрывы >0,5 с: {len(gaps)}' + (f' (с {gaps[0][0]:.1f} с на {gaps[0][1]:.1f} с)' if gaps else '') + f'; низ-уровень {floor:.0f} dBFS' + (' — обрыв!' if gaps else ' — сплошной'), sev)
        if gaps: tip(BAD, f'обрыв/тишина {gaps[0][1]:.1f} с на {gaps[0][0]:.1f} с — проверить стык секций')
    # перегруз/сатурация: доля кадров с крест-фактором <5 дБ и плоские вершины
    xs = x.max(0) if False else np.abs(mono)
    top = float((np.abs(x) > .98 * np.abs(x).max()).mean()); fl = int(((np.abs(np.diff(np.abs(mono))) < 1e-5) & (np.abs(mono[1:]) > .9 * np.abs(mono).max())).sum())
    res['flat_top_samples'] = fl; res['near_peak_frac'] = top
    sev, w = OK, 'без перегруза'
    if fl > 200 or top > .002: sev, w = WARN, 'плоские вершины (клиппинг/жёсткий лимит)'; tip(WARN, 'плоские вершины волны — лимитер мягче/гейн на входе −2 дБ')
    add('лишнее', f'вершины: {fl} плоских сэмплов, у пика {top * 100:.2f}% — {w}', sev)
    R['defects'] = res

# ---------------------------------------------------------------- 8. эмоции
def emotion(vox):
    import librosa
    y = half(vox); sr = SR // 2
    f0, vf, vp = librosa.pyin(y, fmin=65, fmax=500, sr=sr, frame_length=2048, hop_length=512)
    ok = vf & np.isfinite(f0)
    if ok.sum() < 20: add('эмоции', 'F0 не найден (шёпот/шум/мало вокала)', WARN); return
    st = 12 * np.log2(f0[ok] / np.nanmedian(f0[ok])); rg = float(np.percentile(st, 95) - np.percentile(st, 5))
    rms = librosa.feature.rms(y=y, frame_length=2048, hop_length=512)[0][:len(ok)]; rdb = 20 * np.log10(rms + 1e-6)
    peak = rdb.max(); voiced_db = rdb[ok[:len(rdb)]]; dyn = float(np.percentile(voiced_db, 90) - np.percentile(voiced_db, 10)); sd = float(voiced_db.std())
    pause = float((rdb < peak - 40).mean()); med = float(np.nanmedian(f0[ok]))
    R['emotion'] = dict(f0_median_hz=med, f0_range_st=rg, f0_std_st=float(st.std()), loud_dyn_db=dyn, pause_share=pause, voiced_share=float(ok.mean()))
    sc = (rg >= 9) + (dyn >= 10) + (pause > .08)
    sev, w = OK, 'ровно (речитатив)'
    if rg < 4 and dyn < 8: sev, w = WARN, 'монотонно'; tip(WARN, 'голос монотонный — добавить вариацию высоты/громкости (ad-lib, акценты, доп. дубли на хуке)')
    elif rg >= 9 and dyn >= 9: w = 'живо'
    add('эмоции', f'F0 {med:.0f} Гц, диапазон {rg:.1f} полутона, динамика {dyn:.0f} дБ, пауз {pause * 100:.0f}% — {w}', sev)

# ---------------------------------------------------------------- вывод
def main():
    ap = argparse.ArgumentParser(description='Слушатель: отчёт «как слышно»')
    ap.add_argument('file'); ap.add_argument('--voice'); ap.add_argument('--music'); ap.add_argument('--text'); ap.add_argument('--block')
    ap.add_argument('--lang', default='ru', choices=['ru', 'en']); ap.add_argument('--model', default='base'); ap.add_argument('--solo-voice', '--dry', action='store_true', dest='solo')
    ap.add_argument('--no-asr', action='store_true'); ap.add_argument('--json'); ap.add_argument('--full', action='store_true', help='показать все строки метрик (иначе только сводка при нормальном)')
    a = ap.parse_args()
    x = load(a.file); R['file'] = a.file; R['dur_s'] = x.shape[1] / SR; solo = a.solo
    vox = load(a.voice).mean(0) if a.voice else (x.mean(0) if solo else None)
    mus = load(a.music) if a.music else None
    loudness(x, solo); spectrum(x, solo); stereo(x, solo)
    bundle = {}
    if not solo:
        rhythm(x.mean(0), bundle)
    if vox is not None:
        if not solo:
            k, s = (perc_hits(half(mus.mean(0)), half(mus.mean(0)), SR // 2) if mus is not None else perc_hits(bundle['y'], bundle['yp'], bundle['sr']))
            if mus is not None:
                import librosa
                _, yp = librosa.effects.hpss(half(mus.mean(0)), margin=2.0); k, s = perc_hits(half(mus.mean(0)), yp, SR // 2)
            voice_rhythm(vox, bundle, (k, s))
            if mus is not None: vox_vs_music(vox, mus)
            else:
                R['note_hits'] = 'кик/снейр взяты из микса (без --music) — снейр-диапазон загрязнён голосом'
        else: voice_rhythm(vox, None, None)
    elif not solo: vox_vs_music_blind(x.mean(0))
    if not a.no_asr:
        ref = read_text(a.text, a.block) if a.text else None
        try: asr(vox if vox is not None else x.mean(0), a.lang, a.model, ref)
        except Exception as e: R['asr_error'] = str(e)[:200]; add('разборчивость', f'ASR недоступен: {str(e)[:80]}', WARN)
    defects(x, solo, vox)
    if vox is not None: emotion(vox)
    elif not solo: add('эмоции', 'нужен --voice (сухой стем) — по миксу F0 не мерится', OK)
    R['findings'] = [dict(cat=c, text=t, sev=s) for c, t, s in FIND]
    seen = set(); tips = []
    for s, t in sorted(TIPS, key=lambda z: -z[0]):
        if t not in seen: seen.add(t); tips.append(t)
    R['tips'] = tips[:5]
    if a.json:
        with open(a.json, 'w', encoding='utf-8') as f: json.dump(R, f, ensure_ascii=False, indent=1, default=lambda o: o.tolist() if hasattr(o, 'tolist') else float(o))
    print(f'== {os.path.basename(a.file)}  {R["dur_s"]:.1f} с{"  [сухой голос]" if solo else ""}{"  +стемы" if (a.voice and a.music) else ("  +голос" if a.voice else "")}')
    for c, t, s in FIND: print(f'[{MARK[s]:>5}] {c}: {t}')
    worst = max([s for _, _, s in FIND] or [0])
    print('-- как слышно: ' + ('в целом чисто, замечаний нет.' if worst == OK else f'{sum(1 for _, _, s in FIND if s == BAD)} серьёзных, {sum(1 for _, _, s in FIND if s == WARN)} спорных замечаний.'))
    if tips:
        print('-- советы:')
        for i, t in enumerate(tips[:5], 1): print(f' {i}. {t}')
    print('(метрики, не вкус: «ок» = в типичных рамках рэп-микса)')

if __name__ == '__main__': main()
