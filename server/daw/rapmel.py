"""rapmel: мелодичный рэп поверх rapfit. Озвучка (речь любого TTS) -> КАЖДЫЙ слог гласным онсетом на слот 1/16 (rubberband timemap по якорям «начало гласной»)
-> нота из лада бита на слог (контур фразы, слайды, октавные прыжки в хуке) -> WORLD (pyworld): f0 заменяется, спектральная огибающая (форманты) остаётся ->
выравнивание/акценты/гейт дыханий, дубли хука (терция вверх, октава вниз), эхо-броски концов фраз.
Только numpy/scipy/pyworld/soundfile + rubberband. Голос реальных людей не клонируется: сырьё — любой синтез-TTS."""
import os, re, subprocess, tempfile, math, hashlib
import numpy as np, soundfile as sf
from scipy.signal import butter, sosfilt
import rapfit as R

SR = R.SR
ANCHOR_MIX = float(os.environ.get('RM_MIX', '.3')); LEAD = float(os.environ.get('RM_LEAD', '.008'))  # LEAD: слоги чуть раньше слота (с)
#   # якорь слога = flux-онсет + ANCHOR_MIX·(гласная − flux-онсет): между «началом слога» (его ловит onset-детектор listen.py) и ядром гласной (p-центр)
HOOK_CAP = float(os.environ.get('RM_HOOKCAP', '67')); VERSE_CAP = float(os.environ.get('RM_VERSECAP', '62'))   # потолок нот (MIDI): выше ~E4 женская TTS через WORLD перестаёт читаться
USE_RISE = False   # якорь = начало гласной ядра (−6 дБ от пика полосы 250–2800 Гц), подъём по крутизне — для опытов
SCALES = {'minor': [0, 2, 3, 5, 7, 8, 10], 'harm': [0, 2, 3, 5, 7, 8, 11], 'phryg': [0, 1, 3, 5, 7, 8, 10], 'dorian': [0, 2, 3, 5, 7, 9, 10], 'major': [0, 2, 4, 5, 7, 9, 11],
          'mixo': [0, 2, 4, 5, 7, 9, 10], 'lydian': [0, 2, 4, 6, 7, 9, 11]}


def scale_for(mode_text):
    m = (mode_text or '').lower()
    if 'гарм' in m or 'harm' in m: return SCALES['harm']
    if 'фриг' in m or 'phryg' in m: return SCALES['phryg']
    if 'дор' in m or 'dor' in m: return SCALES['dorian']
    if 'лид' in m: return SCALES['lydian']
    if 'миксол' in m: return SCALES['mixo']
    if 'мажор' in m and 'минор' not in m: return SCALES['major']
    return SCALES['minor']


def flow_for(line):
    """ритм-узор потока по профилю бита («геном dark 48% + drill 31% …»): -> (куплет, хук)"""
    ws = [(int(p), n) for n, p in re.findall(r'([a-zа-я]+)\s+(\d+)%', (line or '').lower())]
    top = [n for p, n in sorted(ws, reverse=True)[:2]]
    if 'drill' in top: return 'drill', 'straight'
    if 'rage' in top or 'plugg' in top: return 'offbeat', 'straight'
    if 'dnb' in top or 'break' in top: return 'straight', 'offbeat'
    return 'stopstart', 'straight'


def make_pref(flow):
    """штраф слота (абсолютный индекс 1/16) для ЛЮБОГО слога: узор потока"""
    if flow == 'drill':   # 3-3-2
        good = {0, 3, 6, 8, 11, 14}; return lambda s: 0. if (s % 16) in good else .7
    if flow == 'offbeat':
        good = {0, 2, 6, 8, 10, 14}; return lambda s: 0. if (s % 16) in good else .6
    if flow == 'stopstart':   # короткие связки, пауза на 3-й доле (слоты 8..9 дороже)
        return lambda s: .0 if (s % 2 == 0 and (s % 16) not in (9,)) else .55
    if flow == 'sung':   # «напев»: слоги на восьмых, ударные тянутся к четвертям (длинные ноты)
        return lambda s: 0. if s % 4 == 0 else (.28 if s % 4 == 2 else .95)
    if flow == 'triplet':   # триоли: на долю 0 / 1⅓ / 2⅔ шага -> слоты 0,1,3 (потом сдвигаются на ⅓ шага), слот 2 дороже
        return lambda s: 0. if s % 4 == 0 else (.12 if s % 4 in (1, 3) else .75)
    if flow == 'tight':   # хлёсткий хук: чёткие восьмые, никаких нечётных
        return lambda s: 0. if s % 2 == 0 else .9
    return lambda s: 0. if s % 2 == 0 else .55   # straight: восьмые


def flux_peaks(x, syl, sr=SR):
    """время flux-онсета (пик onset_strength по 200–5000 Гц — как в tools/listen.py) у каждого слога: окно [a−30 мс, v+20 мс]; нет пика -> None"""
    import librosa
    y = librosa.resample(np.asarray(x, np.float32), orig_sr=sr, target_sr=22050); hop = 128
    S = np.abs(librosa.stft(y, n_fft=1024, hop_length=hop)) ** 2; fr = librosa.fft_frequencies(sr=22050, n_fft=1024); m = (fr > 200) & (fr < 5000)
    env = librosa.onset.onset_strength(S=librosa.power_to_db(S[m] + 1e-10), sr=22050, hop_length=hop); h = hop / 22050; out = []
    for q in syl:
        a = max(0, int((q['a'] - .03) / h)); b = int((q['v'] + .02) / h) + 1; seg = env[a:b]
        out.append((a + int(np.argmax(seg))) * h if len(seg) > 1 and seg.max() > .3 * (env.max() + 1e-9) * .25 else None)
    return out


def rise_env(x, sr=SR, hop_ms=2.5):
    """dB-огибающая полосы «гласных» 250–2800 Гц с шагом hop_ms (сглаж. 7,5 мс)"""
    H = int(sr * hop_ms / 1000); k = len(x) // H; y = sosfilt(butter(4, [250, min(2800, sr / 2 - 100)], 'band', fs=sr, output='sos'), x)
    r = np.sqrt((y[:k * H].reshape(k, H) ** 2).mean(1) + 1e-10); e = 20 * np.log10(r); e = np.convolve(np.pad(e, (1, 1), mode='edge'), np.ones(3) / 3, 'valid')
    return e, hop_ms / 1000


def rise_onsets_old(x, centers, sr=SR, win=.055, min_rise=3.0, env=None):
    """время подъёма гласной у каждого слога: максимум крутизны огибающей (прирост за 10 мс) в окне ±win вокруг centers. nan — подъёма нет (≥ min_rise дБ за 10 мс не нашлось)"""
    e, h = env if env is not None else rise_env(x, sr); L = int(round(.01 / h)); d = np.zeros(len(e)); d[:-L] = e[L:] - e[:-L]; out = []
    for c in centers:
        a = max(0, int((c - win) / h)); b = min(len(e) - 1, int((c + win) / h) + 1)
        if b - a < 3: out.append(float('nan')); continue
        i = a + int(np.argmax(d[a:b])); out.append(float((i + L / 2) * h) if d[i] >= min_rise else float('nan'))
    return np.array(out)


def rise_onsets(x, centers, sr=SR, win=.055, min_rise=4.5, env=None):
    """подъёмы гласных: локальные максимумы крутизны огибающей (≥ min_rise дБ за 10 мс, не чаще 45 мс) в аудио, затем ОДНОЗНАЧНОЕ сопоставление слогам (венгерский алгоритм, ≤ win) -> время подъёма у каждого слога или nan"""
    from scipy.signal import find_peaks
    from scipy.optimize import linear_sum_assignment
    e, h = env if env is not None else rise_env(x, sr); L = int(round(.01 / h)); d = np.zeros(len(e)); d[:-L] = e[L:] - e[:-L]
    pk, _ = find_peaks(d, height=min_rise, distance=max(1, int(.045 / h))); P = (pk + L / 2) * h; c = np.asarray(centers, float); out = np.full(len(c), np.nan)
    if len(P) == 0 or len(c) == 0: return out
    C = np.abs(c[:, None] - P[None]); BIG = 1e3; C2 = np.where(C <= win, C, BIG); r, k = linear_sum_assignment(C2)
    for i, j in zip(r, k):
        if C2[i, j] < BIG: out[i] = P[j]
    return out


# ---------- растяжение с якорем «начало гласной» ----------
def warp_line_v(an, slots, grid, out_wav, maxgap=.12, adj=None, vset=None, hold=None, wcap=None):
    """слоги -> слоты: ГЛАСНАЯ каждого слога (q['v'], −6 дБ от пика полосы 250–2800 Гц) попадает ровно на время слота. Согласная перед ней — естественной длины (±20 %),
    пауза внутри строки не длиннее maxgap (вдохи обрезаются), гласная — основная масса растяжки. -> (t_base, dst) dst[j] = dict(a, v, e) время в файле строки"""
    x, sr, syl = an['x'], an['sr'], an['syl']; S = len(syl); T0n = [grid.slot_time(s) - LEAD for s in slots]; T = [t - (adj[j] if adj else 0.) for j, t in enumerate(T0n)]
    # якорь = подъём гласной (максимум крутизны огибающей 250–2800 Гц) в ЧИСТОМ источнике, а не −6 дБ-точка: тот же детектор потом меряет результат
    if vset is None:
        fp = flux_peaks(x, syl, sr); warp_line_v.last_fo = [None if f is None else ANCHOR_MIX * (q['v'] - f) for f, q in zip(fp, syl)]; rs = [(f + ANCHOR_MIX * (q['v'] - f)) if (f is not None and q['v'] - f > -.03) else float('nan') for f, q in zip(fp, syl)]
    else: rs = list(vset)
    syl = [dict(q) for q in syl]; fo_keep = getattr(warp_line_v, 'last_fo', None)
    for j, q in enumerate(syl):
        r = rs[j]; q['v'] = float(np.clip(r if (not np.isnan(r) and abs(r - q['v']) < .06) else q['v'], q['a'], q['e'] - .01))
    cnat = [max(.0, q['v'] - q['a']) for q in syl]; wnat = [max(.04, q['e'] - q['v']) for q in syl]
    gnat = [min(maxgap, max(0., syl[j + 1]['a'] - syl[j]['e'])) if j + 1 < S else 0. for j in range(S)]
    if hold: gnat = [0. if hold[j] else g for j, g in enumerate(gnat)]   # «напев»: у ударных слогов гласная держится до следующего слога без паузы
    cp = [0.] * S; wp = [0.] * S
    for j in range(S):
        if j + 1 < S:
            D = T[j + 1] - T[j]; span = wnat[j] + gnat[j] + cnat[j + 1]; r = D / max(.02, span)
            cn = cnat[j + 1] * min(1.2, max(.8, r)); g = gnat[j] * min(1., max(.5, r))
            w = D - cn - g
            if w < .4 * wnat[j]: k = D / max(.02, (wnat[j] + gnat[j] + cnat[j + 1])); w = max(.03, wnat[j] * k); cn = cnat[j + 1] * k; g = max(0., D - w - cn)
            wp[j] = min(w, wcap * wnat[j]) if wcap else w   # wcap: потолок растяжки гласной (остаток — тишина, а не «резина»)
        else:
            rl = float(np.clip(np.median([(T[k + 1] - T[k]) / max(.05, syl[k + 1]['v'] - syl[k]['v']) for k in range(S - 1)]) if S > 1 else 1., .85, 1.6)); wp[j] = wnat[j] * rl if not wcap else min(wnat[j] * rl, wcap * wnat[j])
    # согласные перед гласной: c' = естественная, но не налезает на предыдущий слог
    for j in range(S):
        cp[j] = cnat[j] * (min(1.2, max(.8, (T[j] - T[j - 1]) / max(.05, syl[j]['v'] - syl[j - 1]['v']))) if j else 1.)
        if j: cp[j] = min(cp[j], max(.0, (T[j] - T[j - 1]) - .5 * wp[j - 1] - .01))
    pre = min(.04, syl[0]['a']); ts0 = syl[0]['a'] - pre; t_base = T0n[0] - cp[0] - pre   # шкала файла: номинальная (поправки adj двигают только узлы)
    knots = [(ts0, 0.)]; dst = []
    for j, q in enumerate(syl):
        da, dv, de = T[j] - cp[j] - t_base, T[j] - t_base, T[j] + wp[j] - t_base
        knots += [(q['a'], da), (q['v'], dv), (q['e'], de)]; dst.append(dict(a=da, v=dv, e=de))
    t_end = min(len(x) / sr, syl[-1]['e'] + .25); knots.append((t_end, knots[-1][1] + (t_end - syl[-1]['e'])))
    K = []
    for s_, d_ in knots:
        if K and (s_ <= K[-1][0] + 1e-4 or d_ <= K[-1][1] + 1e-4): continue
        K.append((s_, d_))
    i0 = int(K[0][0] * sr); seg = x[i0:int(K[-1][0] * sr) + 1]
    tmp = tempfile.mkdtemp(); fi, mp = os.path.join(tmp, 'i.wav'), os.path.join(tmp, 'm.txt'); sf.write(fi, seg, sr, subtype='FLOAT')
    with open(mp, 'w') as fh:
        for s_, d_ in K: fh.write('%d %d\n' % (int(round((s_ - K[0][0]) * sr)), int(round((d_ - K[0][1]) * sr))))
    r = subprocess.run(['rubberband', '-q', '--timemap', mp, '-D', '%.5f' % (K[-1][1] - K[0][1]), fi, out_wav], capture_output=True, text=True)
    if r.returncode != 0: raise RuntimeError('rubberband: ' + r.stderr[-200:])
    warp_line_v.last_v = [q['v'] for q in syl]
    return t_base, [dict(a=d['a'] + (T0n[j] - T[j]), v=d['v'] + (T0n[j] - T[j]), e=d['e'] + (T0n[j] - T[j])) for j, d in enumerate(dst)], K[0][1]


def match_nuclei_out(y, T, sr=SR, win=.055):
    """гласные ядра выходного аудио (R.find_nuclei) -> однозначное сопоставление слогам плана (венгерский алгоритм, ≤ win) -> v ядра или nan"""
    from scipy.optimize import linear_sum_assignment
    N, _ = R.find_nuclei(y.astype(np.float32), sr, 0); out = np.full(len(T), np.nan)
    if not N: return out
    P = np.array([q['v'] for q in N]); C = np.abs(np.asarray(T)[:, None] - P[None]); C2 = np.where(C <= win, C, 1e3); r, k = linear_sum_assignment(C2)
    for i, j in zip(r, k):
        if C2[i, j] < 1e3: out[i] = P[j]
    return out


def warp_refine(an, slots, grid, out_wav, iters=int(os.environ.get('RM_ITERS', '0')), post=None, **kw):
    """warp_line_v (+ необязательная подгонка по выходу: iters>0 сдвигает узлы на невязку ядер) -> t_base, dst, hist, adj, vset, y(после post)"""
    S = len(an['syl']); adj = [0.] * S; hist = []
    for it in range(iters + 1):
        tb, dst, _ = warp_line_v(an, slots, grid, out_wav, adj=adj, **kw)
        y, sr = sf.read(out_wav); y = (y.mean(1) if y.ndim > 1 else y).astype(np.float32); y = post(y, dst) if post else y
        if it == iters: break
        fo = getattr(warp_line_v, 'last_fo', None) or [None] * S; fsy = [dict(a=d['a'], v=d['v'], e=d['e']) for d in dst]; fp = flux_peaks(y, fsy, sr)
        err = np.array([(f - (d['v'] - c)) if (f is not None and c is not None) else 0. for f, d, c in zip(fp, dst, fo)]); err = np.where(np.abs(err) <= .05, err, 0.)
        hist.append(float(np.median(np.abs(err[err != 0])) * 1000) if (err != 0).any() else 0.)
        if np.abs(err).max() < .003: break
        adj = [a + .85 * e for a, e in zip(adj, err)]; vset_keep = None
    return tb, dst, hist, adj, list(warp_line_v.last_v), y


def probe_accuracy(an, slots, grid, work):
    """механическая точность посадки: источник заменяется шумовыми вспышками 12 мс в якорях слогов, те же узлы rubberband -> время вспышки в выходе против слота. -> ошибки мс"""
    syl = an['syl']; sr = an['sr']; x = np.zeros_like(an['x']); rng = np.random.RandomState(1); b = int(.012 * sr)
    for q in syl:
        i = int(q['v'] * sr); x[i:i + b] += rng.randn(min(b, len(x) - i)) * .5 * np.hanning(2 * b)[b:][:min(b, len(x) - i)] * 0 + rng.randn(min(b, len(x) - i)) * .5
    a2 = dict(an, x=x); out = os.path.join(work, 'probe.wav'); tb, dst, _ = warp_line_v(a2, slots, grid, out); y, _ = sf.read(out); y = np.abs(y.astype(np.float32)); k = int(.003 * sr); e = np.convolve(y, np.ones(k) / k, 'same'); errs = []
    for d in dst:
        a, c = int((d['v'] - .04) * sr), int((d['v'] + .06) * sr); a = max(a, 0); seg = e[a:c]
        if len(seg) < 10 or seg.max() < 1e-3: errs.append(float('nan')); continue
        t = a + int(np.argmax(seg > .5 * seg.max())); errs.append((t / sr - d['v']) * 1000)
    return np.array(errs)


# ---------- мелодия ----------
def _notes_of(tonic_pc, scale, lo, hi):
    return [m for m in range(lo, hi + 1) if (m - tonic_pc) % 12 in scale]


def melody(syl, dst, kind, tonic_pc, scale, seed, reg=57):
    """нота (MIDI float) на слог. Куплет: речитатив у тоники (диапазон ±4 ступени), ударные — на аккордовых ступенях (1-3-5), слайд вниз к концу строки. Хук: контур вверх к пику,
    ударные слоги выше, последний ударный — прыжок на октаву; конец строки на тонике/квинте. reg — центр регистра (MIDI)."""
    rnd = np.random.RandomState(seed % (2 ** 31)); n = len(syl)
    base = [m for m in range(reg - 12, reg + 25) if (m - tonic_pc) % 12 == 0]; t0 = min(base, key=lambda m: abs(m - reg))
    steps = sorted(m for m in range(t0 - 8, t0 + 30) if (m - tonic_pc) % 12 in scale)   # лестница ступеней лада вокруг тоники
    ti = steps.index(t0)
    chord = {0, 2, 4}   # ступени 1-3-5
    def deg_of(i): return (i - ti) % len(scale)
    cur = ti + (0 if kind == 'verse' else 2); out = []; last_st = max([j for j in range(n) if syl[j]['stress']] or [n - 1])
    for j in range(n):
        frac = j / max(1, n - 1)
        if kind == 'verse':
            target = ti + int(round(1.5 * math.sin(math.pi * frac * 1.3))) + (-1 if frac > .8 else 0)   # лёгкая дуга и опадание в конце
            tgt_hi = 3
        else:
            target = ti + 2 + int(round(3.2 * math.sin(math.pi * min(1., frac * 1.15))))               # дуга вверх к пику
            tgt_hi = 6
        if syl[j]['stress']:   # ударный: ближайшая аккордовая ступень к цели, ± шум
            cand = [i for i in range(len(steps)) if (i - ti) % len(scale) in chord and abs(i - target) <= 3 and ti - 5 <= i <= ti + tgt_hi + 2]
            cur = min(cand or [target], key=lambda i: abs(i - target) + .3 * abs(i - cur) + .2 * rnd.rand())
        else:   # безударный: шаг ≤1 к цели
            cur = cur + int(np.sign(target - cur)) * (1 if rnd.rand() < .6 else 0)
        cur = int(np.clip(cur, ti - 5, ti + tgt_hi + 2))
        out.append(float(steps[cur]))
    if kind == 'hook':
        out[last_st] += 12 if out[last_st] + 12 <= HOOK_CAP else 0   # октавный прыжок на последнем ударном (только если не выше потолка разборчивости)
        if last_st < n - 1: out[-1] = float(steps[ti + (4 if rnd.rand() < .5 else 0)])   # конец — квинта/тоника
    else:
        out[-1] = float(steps[ti - (len(scale) - 4 if rnd.rand() < .5 else 0)]) if rnd.rand() < .5 else float(steps[ti])
    cap = HOOK_CAP if kind == 'hook' else VERSE_CAP
    out = [m - 12 if m > cap else m for m in out]
    return out


# ---------- WORLD: замена f0 ----------
def _contour(t, syl, dst, notes, glide=.045, long_glide=.14):
    """MIDI-контур по времени t (сек, файл строки): нота слога держится от начала гласной до конца, скольжение между нотами; на длинных слогах скольжение раньше"""
    kn_t, kn_m = [], []
    for j, d in enumerate(dst):
        a = d['v'] - .01; b = d['e']
        if j + 1 < len(dst):
            dur = d['e'] - d['v']; gl = min(long_glide if dur > .28 else glide, max(.02, dst[j + 1]['v'] - d['v'] - .04))
            b = min(b, dst[j + 1]['v'] - gl) if dur <= .28 else dst[j + 1]['v'] - gl
        b = max(b, a + .01)
        kn_t += [a, b]; kn_m += [notes[j], notes[j]]
    kn_t = np.maximum.accumulate(np.array(kn_t) + np.arange(len(kn_t)) * 1e-6)
    return np.interp(t, kn_t, kn_m)


def world_pitch(path_in, path_out, syl, dst, notes_list, tunes, vib_on=True, doubles=(), seed=0, f0_prefix=None, vib=(.3, .22, .12)):
    """path_in: строка (моно, SR). notes_list — основная партия; doubles — [(notes, дБ, задержка мс)] -> (основной, [дубли]) в path_out (+ '_d%d'). tunes — сила привязки .0..1"""
    import pyworld as pw
    x, sr = sf.read(path_in); x = x.astype(np.float64)
    if os.environ.get('RM_NOWORLD'): return [x.astype(np.float32)] * (1 + len(doubles))
    if x.ndim > 1: x = x.mean(1)
    fp = 5.0; f0, t = pw.harvest(x, sr, f0_floor=70, f0_ceil=650, frame_period=fp); f0 = pw.stonemask(x, f0, t, sr)
    sp = pw.cheaptrick(x, f0, t, sr); ap = pw.d4c(x, f0, t, sr); v = f0 > 0
    lf = np.where(v, np.log2(np.maximum(f0, 1.)), 0.)
    # опорная высота слога = медиана log f0 по озвученным кадрам гласной
    ref = np.zeros(len(t)); dv = np.zeros(len(t))
    for j, d in enumerate(dst):
        m = (t >= d['v']) & (t <= d['e']) & v
        med = np.median(lf[m]) if m.sum() >= 3 else (np.median(lf[v]) if v.any() else np.log2(200.))
        reg = (t >= d['a'] - .005) & (t <= (dst[j + 1]['a'] - .005 if j + 1 < len(dst) else d['e'] + .1)); ref[reg] = med
    ref[ref == 0] = np.median(lf[v]) if v.any() else np.log2(200.)
    dev = np.where(v, lf - ref, 0.); dev = np.clip(dev, -.35, .35)
    # время «внутри слога» для вибрато
    res = []
    for k, (notes, tune) in enumerate([(notes_list, tunes)] + [(d[0], tunes) for d in doubles]):
        m = _contour(t, syl, dst, notes)
        tn = float(tunes)
        lg = (m - 69) / 12 + np.log2(440.)
        if vib_on:
            vibc = np.zeros(len(t))
            for j, d in enumerate(dst):
                dur = d['e'] - d['v']
                if dur > vib[0]:
                    mm = (t >= d['v'] + vib[2]) & (t <= d['e']); ramp = np.clip((t[mm] - d['v'] - vib[2]) / .12, 0, 1)
                    vibc[mm] = ramp * vib[1] / 12 * np.sin(2 * np.pi * 5.6 * (t[mm] - d['v']))
            lg = lg + vibc
        new = np.where(v, lg + (1 - tn) * dev, 0.); new = np.where(v, 2 ** new, 0.)
        y = pw.synthesize(new, sp, ap, sr, fp)
        res.append(y.astype(np.float32))
    n = len(x)
    for i, y in enumerate(res):
        y = y[:n] if len(y) >= n else np.pad(y, (0, n - len(y))); res[i] = y
    sf.write(path_out, res[0], sr, subtype='FLOAT')
    return res


def accent_gain(y, dst, syl, kind):
    if os.environ.get('RM_NOGATE'): return y
    """акценты речитатива: ударные слоги громче (+2,5 дБ куплет, +1,5 хук), безударные тише (−1,5 дБ), плавные огибающие; дыхания/паузы между слогами — вниз"""
    g = np.ones(len(y), np.float32)
    for j, d in enumerate(dst):
        a, e = int((d['a'] - .02) * SR), int((d['e'] + .02) * SR); a = max(0, a); e = min(len(y), e)
        if e > a: g[a:e] = 10 ** ((2.5 if kind == 'verse' else 1.5) / 20) if syl[j]['stress'] else 10 ** (-1.2 / 20)
    k = int(.015 * SR); g = np.convolve(g, np.ones(k) / k, 'same'); return y * g


def breath_gate(y, dst, floor_db=-14.):
    if os.environ.get('RM_NOGATE'): return y
    """внутри строки: вне слогов (между e и следующим a) — приглушение (дыхания/шипение), сглаженное"""
    m = np.zeros(len(y), np.float32)
    for j, d in enumerate(dst):
        a, e = int(max(0, d['a'] - .02) * SR), int(min(len(y), (d['e'] + .03) * SR)); m[a:e] = 1.
    k = int(.012 * SR); m = np.convolve(m, np.ones(k) / k, 'same'); lo = 10 ** (floor_db / 20)
    return y * (lo + (1 - lo) * m)


def echo_throw(seg, bpm, db=(-9., -15.), hp=450):
    """эхо-бросок конца фразы: задержки 3/16 и 6/16 доли такта, ФВЧ и лёгкое ФНЧ -> массив той же длины + хвост"""
    d1 = int(60 / bpm * .75 * SR); tail = np.zeros(len(seg) + 2 * d1 + SR // 4, np.float32)
    sos = butter(2, [hp, 6500], 'band', fs=SR, output='sos'); w = sosfilt(sos, seg).astype(np.float32)
    for k, g in zip((1, 2), db): tail[k * d1:k * d1 + len(w)] += w * 10 ** (g / 20)
    return tail



# ---------- стили (версии rapmel): флаги поверх базового rapmel, без стиля всё как раньше ----------
STYLES = {
    # V1 «напев»: хук поётся (tune .65), слоги на 8-х/четвертях, у ударных гласная держится без пауз, вибрато на держащихся
    'v1': dict(tune_verse=.3, tune_hook=.65, flow=('stopstart', 'sung'), hold=True, vib=(.16, .32, .05), dbl_db=-5., hook_gain=1.),
    # V2 «агрессивнее»: стаккато, сильные акценты, ад-либы, громкие дубли, дисторшн по цвету бита, стоп бита перед хуком
    'v2': dict(tune_verse=.2, tune_hook=.3, flow=('drill', 'straight'), stacc=(.12, .3, 4., -2.5, .3), adlib=True, dbl_db=-1., dist=True, distk=.6, stopbeat=.32, throw_db=3.),
    # V3 «флоу»: у каждой строки куплета свой поток, swing сильнее в куплете, оффбит-сдвиги, разные дыхания; хук ровный
    'v3': dict(tune_verse=.25, tune_hook=.35, flow_cycle=('straight', 'triplet', 'drill', 'stopstart', 'triplet'), swing_verse=.3, offshift=True, gap_pen=.15),
    # V4 «чище»: потолок растяжки ×1,6, де-эссер, мягче фильтры/присутствие, плёночная тарелка на концах строк, куплет тише, хук громче
    'v4': dict(tune_verse=.25, tune_hook=.35, wcap=1.6, clean=True, plate=True, verse_gain=-1.5, hook_gain=1.5),
}


def stacc_gain(y, dst, syl, kind, sty):
    """стаккато + сильные акценты: гласная звучит hold секунд, дальше быстрый спад -20 дБ до следующего слога; ударные +acc дБ, безударные -un дБ"""
    hv, hh, acc, un, fl = sty['stacc']; hold = hh if kind == 'hook' else hv; g = np.ones(len(y), np.float32)
    for j, d in enumerate(dst):
        a, e = int(max(0, d['a'] - .02) * SR), min(len(y), int((d['e'] + .02) * SR))
        if e <= a: continue
        lvl = 10 ** ((acc if syl[j]['stress'] else un) / 20); g[a:e] = lvl
        h = int((d['v'] + hold) * SR)
        if h < e - 10:
            f = min(int(.03 * SR), e - h); g[h:h + f] = lvl * np.linspace(1, fl, f); g[h + f:e] = lvl * fl
    k = int(.008 * SR); g = np.convolve(g, np.ones(k) / k, 'same'); return y * g


def plate_tail(seg, rt=.9, wet=-13., seed=7):
    """короткая тарелка-«плёнка» на конце строки: синтетический IR (шум·exp-спад, ФВЧ 300 / ФНЧ 5 кГц), лёгкая лента (tanh); -> хвост той же длины + rt"""
    from scipy.signal import fftconvolve
    rnd = np.random.RandomState(seed); n = int(rt * SR); t = np.arange(n) / SR; ir = rnd.randn(n) * np.exp(-6.9 * t / rt); ir[:int(.012 * SR)] *= np.linspace(0, 1, int(.012 * SR))
    ir = sosfilt(butter(2, [300, 5000], 'band', fs=SR, output='sos'), ir).astype(np.float32); ir /= np.sqrt((ir ** 2).sum()) + 1e-9
    w = fftconvolve(np.tanh(1.3 * seg), ir)[:len(seg) + n].astype(np.float32); return w * 10 ** (wet / 20)


def dist_param(line):
    """сила дисторшна голоса по цвету бита: доля dark+rage в профиле «геном dark 48% + …» -> параметр asoftclip"""
    ws = {n: int(p) for n, p in re.findall(r'([a-zа-я]+)\s+(\d+)%', (line or '').lower())}
    return float(np.clip(1.6 + 3.2 * (ws.get('dark', 0) + ws.get('rage', 0) + .5 * ws.get('drill', 0)) / 100., 1.4, 3.0))


def triplet_slots(slots):
    """слоты 1/16 -> с дробной частью для триольной сетки: позиция 1 доли шага +⅓, позиция 3 −⅓ (0, 1⅓, 2⅔ шага на долю)"""
    return [s + (1 / 3. if s % 4 == 1 else (-1 / 3. if s % 4 == 3 else 0)) for s in slots]


def _note_name(m): return 'C C# D D# E F F# G G# A A# B'.split()[int(round(m)) % 12] + str(int(round(m)) // 12 - 1)


def build_vox_mel(plan, an_by_id, grid, dur, work, tonic_pc, scale, bpm, tune_verse=.7, tune_hook=.95, reg=57, seed=1, dbl_hook=True, log=print, throws=True, style=None):
    """plan: [{name, items:[{id,bar,B,slots}]}] -> (vox, ev=[(время гласной слога, ударный, секция, id)], инфо). Строка: warp_line_v -> нота на слог -> WORLD -> акценты/гейт -> позиция."""
    R.SWING_ON = True; sty = style or {}; sw0 = grid.swing; vibp = sty.get('vib', (.3, .22, .12)); nad = 0
    n = int((dur + 2) * SR); vox = np.zeros(n, np.float32); vmain = np.zeros(n, np.float32); ev = []; notes_all = []; cache = {}
    for si, sec in enumerate(plan):
        kind = 'hook' if sec['name'] == 'hook' else 'verse'; tune = tune_hook if kind == 'hook' else tune_verse
        if 'swing_verse' in sty: grid.swing = sty['swing_verse'] if kind == 'verse' else sty.get('swing_hook', sw0)
        for k, it in enumerate(sec['items']):
            an = an_by_id[it['id']]; key = (it['id'], tuple(it['slots']), kind)
            if key not in cache:
                tag = 's%d_%d' % (si, k); wav = os.path.join(work, tag + '_v.wav'); sd = int(hashlib.md5(('%s%d' % (it['id'], seed)).encode()).hexdigest()[:6], 16)
                sdst = [dict(a=q['a'], v=q['v'], e=q['e']) for q in an['syl']]   # высота ставится на ИСХОДНОМ аудио (в его времени), потом всё растягивается на сетку
                notes = melody(an['syl'], sdst, kind, tonic_pc, scale, sd, reg=reg + (1 if kind == 'hook' else 0))
                steps = sorted(m for m in range(30, 100) if (m - tonic_pc) % 12 in scale)
                def third_up(m):
                    i = min(range(len(steps)), key=lambda q: abs(steps[q] - m)); return float(steps[min(len(steps) - 1, i + 2)])
                dbls = []
                if kind == 'hook' and dbl_hook:
                    dbo = float(sty.get('dbl_db', os.environ.get('RM_DBL', '-9'))); dbls = [([third_up(m) for m in notes], -11. + dbo, 16), ([m - 12 for m in notes], -13. + dbo, 24)]
                src = os.path.join(work, tag + '_src.wav'); sf.write(src, an['x'], an['sr'], subtype='FLOAT')
                res = world_pitch(src, os.path.join(work, tag + '_p.wav'), an['syl'], sdst, notes, tune, doubles=dbls, vib=vibp)
                an0 = dict(an, x=res[0])
                if sty.get('stacc'): post = lambda yy, dd: breath_gate(stacc_gain(yy, dd, an['syl'], kind, sty), dd)
                else: post = lambda yy, dd: breath_gate(accent_gain(yy, dd, an['syl'], kind), dd)
                wkw = dict(hold=[bool(q['stress']) for q in an['syl']] if (sty.get('hold') and kind == 'hook') else None, wcap=sty.get('wcap'))
                tb, dst, hist, adj, vset, y = warp_refine(an0, it['slots'], grid, wav, post=post, **wkw); ymain = y.copy()
                for (nn, dbv, ms), rd in zip(dbls, res[1:]):
                    wd = os.path.join(work, tag + '_d.wav'); warp_line_v(dict(an, x=rd), it['slots'], grid, wd, adj=adj, vset=vset, **wkw); yd, _ = sf.read(wd); yd = yd.astype(np.float32); yd = yd.mean(1) if yd.ndim > 1 else yd
                    yd = post(yd, dst); m_ = min(len(yd), len(y)); sh = int(ms / 1000 * SR); yy = np.zeros_like(y); yy[sh:m_] = yd[:m_ - sh]; y = y + yy * 10 ** (dbv / 20)
                lg = 10 ** (sty.get(kind + '_gain', 0.) / 20); y = y * lg; ymain = ymain * lg
                if sty.get('plate'):   # плёночная тарелка только на конце строки (последний слог)
                    e_ = int((dst[-1]['e'] + .05) * SR); s_ = max(0, e_ - int(.30 * SR)); tl = plate_tail(y[s_:e_], rt=.85, wet=-11. if kind == 'hook' else -14.)
                    y = np.pad(y, (0, max(0, s_ + len(tl) - len(y)))); y[s_:s_ + len(tl)] += tl; ymain = np.pad(ymain, (0, len(y) - len(ymain)))
                cache[key] = (y, tb, dst, notes, ymain)
            y, tb, dst, notes, ymain = cache[key]
            i0 = int(round(tb * SR)); i0c = max(0, i0); seg = y[i0c - i0:].copy(); n_ = min(len(seg), n - i0c); seg = seg[:n_]; fade = int(.004 * SR)
            if len(seg) > 2 * fade: seg[:fade] *= np.linspace(0, 1, fade); seg[-fade:] *= np.linspace(1, 0, fade)
            vox[i0c:i0c + n_] += seg; vm_ = ymain[i0c - i0:][:n_]; vmain[i0c:i0c + n_] += vm_ * (1 if len(vm_) == n_ else 1)
            if throws:   # эхо-бросок: хвост последнего слога (последние 0,35 с) уходит в дилей
                e_ = int((dst[-1]['e'] + .05) * SR); s_ = max(0, e_ - int(.35 * SR)); to = float(os.environ.get('RM_THR', '-5')) + sty.get('throw_db', 0.); th = echo_throw(y[s_:e_], bpm, (-8. + to, -14. + to) if kind == 'hook' else (-11. + to, -17. + to))
                pos = max(0, int(round(tb * SR)) + s_)
                m_ = min(len(th), n - pos) if th is not None else 0
                if m_ > 0: vox[pos:pos + m_] += th[:m_]
            if sty.get('adlib'):   # ад-либ: повтор последнего слога строки через ~долю, тише и с эхом; только если не налезает на следующую строку
                nxt = grid.slot_time(sec['items'][k + 1]['slots'][0]) if k + 1 < len(sec['items']) else (plan[si + 1]['t0'] if si + 1 < len(plan) else 1e9)
                a0 = max(0, int((dst[-1]['v'] - .06) * SR)); b0 = int((dst[-1]['e'] + .04) * SR); pc = ymain[a0:b0].copy(); beat = 60. / bpm
                tad = tb + dst[-1]['v'] - .06 + max(beat, dst[-1]['e'] - dst[-1]['v'] + .08)
                if len(pc) > int(.08 * SR) and tad + len(pc) / SR + .5 * beat < nxt - .05:
                    pc = sosfilt(butter(2, 420, 'high', fs=SR, output='sos'), pc).astype(np.float32); f_ = int(.006 * SR); pc[:f_] *= np.linspace(0, 1, f_); pc[-f_:] *= np.linspace(1, 0, f_)
                    ad = np.zeros(len(pc) + int(1.2 * SR), np.float32); ad[:len(pc)] = pc * 10 ** (-7. / 20); th2 = echo_throw(pc, bpm, (-10., -16.)); ad[:min(len(th2), len(ad))] += th2[:len(ad)]
                    p_ = int(round(tad * SR)); m_ = min(len(ad), n - p_)
                    if m_ > 0: vox[p_:p_ + m_] += ad[:m_]; nad += 1
            for q, d in zip(an['syl'], dst): ev.append((float(tb + d['v']), bool(q['stress']), sec['name'], it['id']))
            notes_all.append([_note_name(m) for m in notes])
    R.SWING_ON = False; grid.swing = sw0
    sf.write(os.path.join(work, 'vox_main.wav'), vmain, SR, subtype='PCM_24')
    return vox, ev, dict(notes=notes_all, adlibs=nad)


# ---------- метрика по реальному аудио ----------
def measure_onsets(path, grid, ev_plan, tol=.02):
    """по ВЫХОДНОМУ стему: ядра гласных (R.find_nuclei) однозначно сопоставляются слогам плана (≤55 мс). detected — доля слогов с найденным ядром; all_pm20 — доля ВСЕХ слогов с ядром в ±tol от слота
    (слог без ядра = промах); pm20_detected — среди найденных. Ударные на слотах кика/снейра: то же относительно слота (он совпадает с временем кика/снейра)."""
    x, sr = sf.read(path, always_2d=True); x = x.mean(1).astype(np.float32)
    if sr != SR:
        import librosa; x = librosa.resample(x, orig_sr=sr, target_sr=SR); sr = SR
    T = np.array([e[0] for e in ev_plan]); st = np.array([e[1] for e in ev_plan]); V = match_nuclei_out(x, T, sr); ok = ~np.isnan(V); dd = V - T
    hits = np.array(sorted(list(grid.ktime.values()) + list(grid.stime.values()))); onh = np.array([np.abs(hits - t).min() <= .012 for t in T]); sel = st & onh
    out = dict(n=len(T), detected=float(ok.mean()), median_off_ms=float(np.median(dd[ok]) * 1000) if ok.any() else 0., p90_abs_ms=float(np.percentile(np.abs(dd[ok]), 90) * 1000) if ok.any() else 0.,
               all_pm20=float((np.abs(np.nan_to_num(dd, nan=1.)) <= tol).mean()), pm20_detected=float((np.abs(dd[ok]) <= tol).mean()) if ok.any() else 0., stressed_total=int(st.sum()), stressed_hit_slots=int(sel.sum()))
    if sel.any():
        o = sel & ok; out['stressed_hit_pm20'] = float((np.abs(dd[o]) <= tol).sum() / sel.sum()); out['stressed_hit_pm20_detected'] = float((np.abs(dd[o]) <= tol).mean()) if o.any() else 0.
    return out


def rap_chain(inp, out, bpm, style=None, line=None):
    if os.environ.get('RM_SPEECHCHAIN'):
        import ext_track; return ext_track.speech_chain(inp, out, bpm)
    """цепочка мелодичного рэпа: ФВЧ, де-эссер, два каскада компрессии (выравнивание слогов), чистка 320/600 Гц, присутствие, мягкое насыщение, воздух, короткая комната"""
    d = 60000 / bpm * .75; sty = style or {}
    if sty.get('clean'):   # V4: мягче ФВЧ/присутствие, двойной де-эссер, меньше насыщения и воздуха, срез сверху
        af = ('highpass=f=105,deesser=i=0.85:m=0.6:f=0.5,acompressor=threshold=-30dB:ratio=2.6:attack=4:release=70:makeup=3,equalizer=f=320:t=q:w=1.1:g=-2.5,equalizer=f=600:t=q:w=1:g=-1.2,'
              'acompressor=threshold=-23dB:ratio=3:attack=8:release=90:makeup=3.5,equalizer=f=2600:t=q:w=.9:g=2.2,asoftclip=type=tanh:param=1.1,equalizer=f=4200:t=q:w=1:g=1,equalizer=f=9000:t=q:w=.8:g=.5,'
              'deesser=i=0.7:m=0.5:f=0.62,lowpass=f=13000,aecho=0.9:0.85:38|%.0f:0.08|0.10,alimiter=limit=0.9:level=disabled' % d)
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', inp, '-af', af, '-ac', '2', '-c:a', 'pcm_s24le', out], check=True); return
    sc = 'asoftclip=type=tanh:param=%.2f' % (1.4 + (dist_param(line) - 1.4) * sty.get('distk', 1.) if sty.get('dist') else 1.4)
    af = ('highpass=f=140,deesser=i=0.5:m=0.5:f=0.5,acompressor=threshold=-32dB:ratio=3:attack=3:release=55:makeup=3,equalizer=f=320:t=q:w=1.1:g=-3,equalizer=f=600:t=q:w=1:g=-1.5,'
          'acompressor=threshold=-24dB:ratio=3.5:attack=6:release=80:makeup=4,equalizer=f=2600:t=q:w=.9:g=3.5,' + sc + ',equalizer=f=4200:t=q:w=1:g=2.5,equalizer=f=9000:t=q:w=.8:g=2,'
          'lowpass=f=15000,aecho=0.9:0.85:38|%.0f:0.10|0.12,alimiter=limit=0.9:level=disabled' % d)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', inp, '-af', af, '-ac', '2', '-c:a', 'pcm_s24le', out], check=True)
