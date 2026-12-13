#!/usr/bin/env python3
"""Адаптация голоса к звучанию трека: бит (аудио + info + события) -> «цвет» (непрерывный вектор) -> параметры голосовой цепочки.
Цвет c = {dirt, bright, space, width, lofi} в 0..1 (0 = чисто/тёмно/сухо/узко/студия). Пресеты clean / mid / dirty — фиксированные точки; auto — по измерению бита.
  beat_color(wav, info, ev, bpm)  -> dict(raw=метрики, c=вектор, dist=тип искажения по профилю, ...)
  chain_params(c, bpm, dist)      -> параметры цепочки (сатурация/краш/фузз/дисторшн в цвет бита, полка/присутствие, де-эссер, ревер/дилей, лента/шум, тюн, ширина дублей)
  apply_chain(x, P, bpm, ...)     -> (стерео голос, дубль, голос до FX-посылок для замера)
  voice_metrics(x)                -> метрики согласия голос <-> бит (центроид, наклон, 5–10 кГц, крест-фактор, «грязь»)"""
import os, sys, json, math, subprocess
import numpy as np, soundfile as sf, librosa
from scipy.signal import butter, sosfilt, welch, lfilter
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'server', 'daw'))
SR = 44100
KEYS = ('dirt', 'bright', 'space', 'width', 'lofi')
PRESETS = {'clean': dict(dirt=.05, bright=.50, space=.25, width=.35, lofi=.03), 'mid': dict(dirt=.40, bright=.50, space=.40, width=.50, lofi=.20), 'dirty': dict(dirt=.90, bright=.62, space=.30, width=.60, lofi=.30)}


def sos(kind, f, order=2, sr=SR):
    return butter(order, f, kind, fs=sr, output='sos')


def mono(x): return x.mean(1) if x.ndim > 1 else x


# ---------------- измерение ----------------
def spec_metrics(x, sr=SR, voiced_only=False):
    """x моно. -> centroid, tilt (дБ/окт, 200–8000), hf5_10 (дБ отн. всего), hf3_10, flat3_10, rolloff95, crest (дБ по 50-мс RMS-кадрам и пиков)"""
    x = np.asarray(mono(x), np.float32)
    if voiced_only:   # кадры громче -40 дБ от пика
        H = int(.05 * sr); k = len(x) // H; fr = x[:k * H].reshape(k, H); e = 10 * np.log10((fr ** 2).mean(1) + 1e-12); fr = fr[e > e.max() - 40]; x = fr.reshape(-1)
    f, p = welch(x, sr, nperseg=8192); p = p + 1e-20; tot = p[(f > 60) & (f < 18000)].sum()
    band = lambda a, b: p[(f >= a) & (f < b)].sum()
    cen = float((f * p)[(f > 60) & (f < 16000)].sum() / p[(f > 60) & (f < 16000)].sum()); m = (f >= 200) & (f <= 8000); sl = float(np.polyfit(np.log2(f[m]), 10 * np.log10(p[m]), 1)[0])
    cs = np.cumsum(p[(f > 60) & (f < 20000)]); ro = float(f[(f > 60) & (f < 20000)][np.searchsorted(cs, .95 * cs[-1])])
    m3 = (f >= 3000) & (f < 10000); flat = float(np.exp(np.mean(np.log(p[m3]))) / np.mean(p[m3]))
    H = int(.05 * sr); k = len(x) // H; rms = np.sqrt((x[:k * H].reshape(k, H) ** 2).mean(1)); act = rms > rms.max() * .02
    crest = float(20 * np.log10(np.abs(x).max() / (np.sqrt((x[:k * H].reshape(k, H)[act] ** 2).mean()) + 1e-9)))
    return dict(centroid=round(cen), tilt=round(sl, 2), hf5_10=round(10 * np.log10(band(5000, 10000) / tot), 2), hf3_10=round(10 * np.log10(band(3000, 10000) / tot), 2), hf10_16=round(10 * np.log10(band(10000, 16000) / tot), 2),
                flat3_10=round(flat, 3), rolloff95=round(ro), crest=round(crest, 2))


def tail_ratio(x, ev, sr=SR):
    """хвост ревера/пространство: после снейров огибающая в 1.5–6 кГц через 250–400 мс vs 0–60 мс (дБ, чем ближе к 0 — тем «мокрее»)"""
    x = sosfilt(sos('bandpass', [1500, 6000], 2), mono(x)); r = []
    for t, v in ev.get('snare', []):
        if v < .3: continue
        a = int(t * sr);
        if a + int(.45 * sr) > len(x): continue
        e0 = np.sqrt(np.mean(x[a:a + int(.06 * sr)] ** 2)) + 1e-9; e1 = np.sqrt(np.mean(x[a + int(.25 * sr):a + int(.40 * sr)] ** 2)) + 1e-9; r.append(20 * np.log10(e1 / e0))
    r = [v for v in r if np.isfinite(v)]; return float(np.median(r)) if len(r) >= 4 else -14.


def width_db(x, sr=SR):
    """доля боковой компоненты (дБ отн. центра) в 150–8000 Гц"""
    if x.ndim < 2: return -40.
    m = sosfilt(sos('bandpass', [150, 8000], 2), (x[:, 0] + x[:, 1]) / 2); s = sosfilt(sos('bandpass', [150, 8000], 2), (x[:, 0] - x[:, 1]) / 2)
    return float(10 * np.log10((s ** 2).mean() / ((m ** 2).mean() + 1e-12) + 1e-9))


def dirt_proxy(sm):
    """грязь по спектру/динамике (для бита и голоса одинаково): низкий крест-фактор, много верха 3–10 кГц, шумоподобный верх (плоский спектр)"""
    return float(np.clip((12.5 - sm['crest']) / 5., -.5, 1.5) * .35 + np.clip((sm['hf3_10'] + 22) / 10., -.5, 1.5) * .35 + np.clip((sm['flat3_10'] - .08) / .25, -.5, 1.5) * .3)


def info_dirt(info):
    """априор из профиля трека (info.dist): мастер/ударные/808 + биткраш/шум"""
    d = (info or {}).get('dist') or {}; t = 0.
    for k, w in (('master', .55), ('drums', .3), ('b808', .15)):
        v = d.get(k)
        if v: t += w * float(v[1]) * (1.4 if v[0] in ('hard', 'fuzz', 'fold', 'crush', 'crushn', 'gcrush') else 1.)
    if d.get('crushBits'): t += .25
    if d.get('noise'): t += .05
    return float(np.clip(t * 1.4, 0, 1))


def dist_type(info):
    """тип искажения голоса «в цвет бита» по профилю: самый жёсткий из master/drums/b808/types"""
    d = (info or {}).get('dist') or {}; order = ['gcrush', 'crushn', 'crush', 'fuzz', 'fold', 'hard', 'tube', 'tape', 'tapep', 'amp', 'ring', 'dmp3', 'soft', 'sat']
    cand = [d[k][0] for k in ('master', 'drums', 'b808') if d.get(k)] + list(d.get('types') or [])
    for t in order:
        if t in cand: return t
    return 'soft'


def lin(v, a, b): return float(np.clip((v - a) / (b - a), 0, 1))


def beat_color(wav, info=None, ev=None, bpm=None):
    """wav — путь/массив (T,2). -> dict(raw, c, dist, lofi_flags)"""
    x, sr = (sf.read(wav, always_2d=True) if isinstance(wav, str) else (wav, SR)); x = x.astype(np.float32)
    if sr != SR: x = librosa.resample(x.T, orig_sr=sr, target_sr=SR).T
    m = mono(x); sm = spec_metrics(m); tl = tail_ratio(x, ev or {}); wd = width_db(x); info = info or {}
    dp_ = dirt_proxy(sm); di = info_dirt(info); fxn = str(info.get('fx') or '').lower(); rs = 0.
    for k_, v_ in (('cave', .9), ('hall', .8), ('dubby', .7), ('wide', .6), ('plate', .55), ('tape', .4), ('slap', .3), ('tight', .2), ('dry', .05)):
        if k_ in fxn: rs = max(rs, v_)
    lofi_f = [k for k in ('tape', 'tapep', 'dmp3', 'crush', 'crushn') if k in ((info.get('dist') or {}).get('types') or [])]
    c = dict(dirt=float(np.clip((.7 * di + .3 * lin(dp_, .55, .95)) if (info.get('dist') is not None) else lin(dp_, .5, .95), 0, 1)),
             bright=float(np.clip(.4 * lin(np.log2(sm['centroid'] / 300), 1.0, 3.4) + .35 * lin(sm['tilt'], -9., -3.5) + .25 * lin(sm['hf5_10'], -30, -17), 0, 1)),
             space=float(np.clip((.4 * lin(tl, -18, -2) + .6 * lin(rs, .1, .9)) if rs > 0 else lin(tl, -18, -2), 0, 1)),
             width=float(np.clip(lin(wd, -16, -3), 0, 1)),
             lofi=float(np.clip(.55 * lin(-sm['hf10_16'], 20, 38) + .25 * (1 if lofi_f else 0) + .2 * (1 if (info.get('tex') or {}).get('bed') == 'vinyl' else 0), 0, 1)))
    return dict(raw=dict(sm, tail_db=round(tl, 1), width_db=round(wd, 1), dirt_proxy=round(dp_, 3), dirt_info=round(di, 2), fx_size=rs), c={k: round(v, 3) for k, v in c.items()}, dist=dist_type(info), lofi_flags=lofi_f)


# ---------------- параметры цепочки ----------------
def chain_params(c, bpm, dist='soft', crush_bits=None):
    """непрерывное отображение c -> параметры (чисто <-> середина <-> грязно). Все величины гладкие по c"""
    d, b, s, w, lf = (c[k] for k in KEYS); hi = max(0., d - .5) * 2   # «выше середины»: крашу/фузз подмешиваем только там
    P = dict(c=dict(c), dist=dist, sat_drive=1. + 2.4 * d, sat_mix=.15 + .55 * d, dist_mix=.05 + .5 * d * d + .15 * d, dist_amount=.3 + 1.6 * d,
             crush_mix=.45 * hi * (1 if dist in ('crush', 'crushn', 'gcrush', 'dmp3') else .5) + .25 * lf * d, crush_bits=int(round(11 - 5 * hi - 2 * lf)) if crush_bits is None else int(crush_bits), crush_div=int(2 + round(2 * hi + 2 * lf)),
             fuzz_mix=.3 * hi * (1 if dist in ('fuzz', 'hard', 'fold') else .45),
             pres_db=1.0 + 3.5 * b + 2.0 * d, shelf_db=-3.5 + 7.0 * b + 1.5 * d - 3.0 * lf, deess=.30 + .45 * b + .25 * d, lp_hz=14000 - 8800 * lf - 1500 * (1 - b), hp_hz=130 + 70 * lf,
             rev_rt=.45 + 2.3 * s, rev_wet=.05 + .22 * s * (1 - .3 * d), rev_pre=.008 + .02 * s, dly_frac=.1875 if s < .55 else .375, dly_wet=.05 + .24 * s, dly_fb=.25 + .3 * s, dly_tone=2400 + 3600 * b * (1 - lf),
             wow_ms=.2 + 1.6 * lf, hiss_db=-66 + 20 * lf, crackle=max(0., lf - .35) * 1.2, tune=float(np.clip(.2 + .45 * d + .25 * max(0, b - .4) * 2 - .3 * lf, .1, .95)), fshift=1. + .07 * (b - .5) * 2 - .03 * lf + .03 * d,
             dbl_db=-19 + 8 * w, dbl_cents=7 + 15 * w, dbl_haas_ms=5 + 15 * w, comp_ratio=2.2 + 1.6 * d)
    return P


# ---------------- DSP ----------------
def shape(x, kind, k):
    x = x.astype(np.float32)
    if kind == 'soft' or kind in ('tapep', 'tape', 'sat', 'dmp3', 'amp'): return np.tanh(x * k) / np.tanh(k)
    if kind == 'hard': return np.clip(x * k, -1, 1) / 1.0
    if kind == 'tube': y = x * k; y = np.where(y > 0, np.tanh(y), np.tanh(y * .55) * 1.1); return y - y.mean()
    if kind == 'fold': y = x * k * 1.2; return (np.sin(y * np.pi / 2) if np.abs(y).max() > 1 else y)
    if kind == 'fuzz': y = np.tanh(x * k * 2.2 + .15) - np.tanh(.15); return y
    if kind == 'ring': return x * (1 + .12 * np.sin(2 * np.pi * 180 * np.arange(len(x)) / SR))
    return np.tanh(x * k) / np.tanh(k)


def crush_fx(x, bits, div):
    q = 2. ** (bits - 1); y = np.round(np.clip(x, -1, 1) * q) / q
    if div > 1: y = np.repeat(y[::div], div)[:len(x)]; y = np.pad(y, (0, len(x) - len(y)))
    return y.astype(np.float32)


def shelf(x, f0, gain_db, kind='high', sr=SR, Q=.707):
    """RBJ-полка (high/low) и пик (peak)"""
    A = 10 ** (gain_db / 40); w0 = 2 * np.pi * f0 / sr; cw, sw = np.cos(w0), np.sin(w0); al = sw / (2 * Q)
    if kind == 'high': b0 = A * ((A + 1) + (A - 1) * cw + 2 * np.sqrt(A) * al); b1 = -2 * A * ((A - 1) + (A + 1) * cw); b2 = A * ((A + 1) + (A - 1) * cw - 2 * np.sqrt(A) * al); a0 = (A + 1) - (A - 1) * cw + 2 * np.sqrt(A) * al; a1 = 2 * ((A - 1) - (A + 1) * cw); a2 = (A + 1) - (A - 1) * cw - 2 * np.sqrt(A) * al
    else: b0 = 1 + al * A; b1 = -2 * cw; b2 = 1 - al * A; a0 = 1 + al / A; a1 = -2 * cw; a2 = 1 - al / A
    return lfilter(np.array([b0, b1, b2]) / a0, np.array([1, a1 / a0, a2 / a0]), x).astype(np.float32)


def deess_dyn(x, strength, lo=4800., hi=10000.):
    """динамический де-эссер: полоса lo–hi прижимается, когда её огибающая > thr * огибающей 1–4 кГц"""
    if strength <= .01: return x
    bh = sosfilt(sos('bandpass', [lo, hi], 2), x); bm = sosfilt(sos('bandpass', [1000, 4000], 2), x); sm = lambda a: np.sqrt(np.maximum(sosfilt(sos('lowpass', 120, 1), a ** 2), 0))
    thr = 1.1 - .75 * strength; g = np.minimum(1., thr * (sm(bm) + 2e-4) / (sm(bh) + 1e-9)); g = sosfilt(sos('lowpass', 60, 1), g).clip(.15, 1)
    return (x - bh + bh * g).astype(np.float32)


def reverb_ir(x, rt, wet, pre=.01, damp=6500, seed=3):
    """короткая диффузная реверберация шумовой импульсной характеристикой (экспоненциальный спад, затухающие верха); возвращает ТОЛЬКО мокрое"""
    n = int(max(.15, rt) * SR * 1.1); rs = np.random.RandomState(seed); t = np.arange(n) / SR; ir = rs.randn(n) * np.exp(-6.9 * t / max(rt, .1)); ir = sosfilt(sos('lowpass', damp, 2), ir)
    ir = np.concatenate([np.zeros(int(pre * SR)), ir]); ir /= np.sqrt((ir ** 2).sum()) + 1e-9
    from scipy.signal import fftconvolve
    return (fftconvolve(x, ir)[:len(x)] * wet * 2.2).astype(np.float32)


def delay_send(x, bpm, frac, fb, tone, wet, ph):
    """дилей на долях (3/16 или 3/8): только хвосты фраз (маска ph), ping-pong -> (L, R)"""
    d = int(60. / bpm * 4 * frac * SR); n = len(x); L = np.zeros(n, np.float32); R = np.zeros(n, np.float32); g = sosfilt(sos('lowpass', tone, 1), x * ph)
    for k in range(1, 7):
        a = g * (fb ** (k - 1)) * wet; o = k * d
        if o >= n: break
        (L if k % 2 else R)[o:] += a[:n - o]
    return L, R


def wobble(x, depth_ms, f=.5, flut_ms=.3, ff=6., seed=1):
    t = np.arange(len(x)) / SR; rs = np.random.RandomState(seed); d = (depth_ms * np.sin(2 * np.pi * f * t + rs.rand() * 6) + flut_ms * np.sin(2 * np.pi * ff * t)) * SR / 1000
    return np.interp(np.arange(len(x)) + d, np.arange(len(x)), x).astype(np.float32)


def parallel_dist(x, P):
    """низ (<hp 160 Гц) сухой, выше — сатурация + искажение «в цвет бита» + краш/фузз параллельно; уровень по телу (<1.5 кГц) выровнен"""
    lo = sosfilt(sos('lowpass', 160, 2), x); hi = x - lo
    y = hi * (1 - P['sat_mix']) + shape(hi, 'soft', P['sat_drive']) * P['sat_mix'] * .8
    dd = shape(hi, P['dist'], 1. + P['dist_amount'] * 3.); dd = shelf(dd, 3200, 2.5, 'peak', Q=.9) if P['c']['bright'] > .45 else dd
    y = y + (dd - hi) * P['dist_mix']
    if P['crush_mix'] > .01: y = y + (crush_fx(hi, P['crush_bits'], P['crush_div']) - hi) * P['crush_mix']
    if P['fuzz_mix'] > .01: y = y + (shape(hi, 'fuzz', 2.5 + 3 * P['c']['dirt']) * .8 - hi) * P['fuzz_mix']
    out = lo + y; b0 = sosfilt(sos('lowpass', 1500, 2), x); b1 = sosfilt(sos('lowpass', 1500, 2), out); g = np.sqrt(((b0 ** 2).mean() + 1e-12) / ((b1 ** 2).mean() + 1e-12)); return (out * float(np.clip(g, .6, 1.3))).astype(np.float32)


def autotune_world(x, k0, scale, strength, fshift, glide_ms=22.):
    """мягкий тюн WORLD к ступеням лада (как в vocal_styles), + сдвиг формант"""
    import voxstyle as V
    W = V.WorldStem(x, floor=80, ceil=1000); f0 = W.f0.copy(); v = f0 > 0; m = np.zeros_like(f0); m[v] = 69 + 12 * np.log2(f0[v] / 440.); pcs = np.array(sorted({(k0 + s) % 12 for s in scale})); cand = np.arange(36, 100); cand = cand[np.isin(cand % 12, pcs)]
    tgt = m.copy(); tgt[v] = cand[np.abs(m[v][:, None] - cand[None, :]).argmin(1)]; k = max(1, int(round(glide_ms / W.fp))); out = m.copy(); idx = np.where(v)[0]
    if len(idx):
        for s in np.split(idx, np.where(np.diff(idx) > 1)[0] + 1):
            sm = np.convolve(np.pad(tgt[s], (k, k), mode='edge'), np.ones(2 * k + 1) / (2 * k + 1), 'valid')[:len(s)]; out[s] = m[s] + strength * (sm - m[s])
    f = np.where(v, 440. * 2 ** ((out - 69) / 12), 0.); y = W.synth(f0=f, fshift=fshift); y = np.pad(y, (0, max(0, len(x) - len(y))))[:len(x)]
    uv = np.repeat((W.f0 > 0).astype(np.float32), int(W.fp * SR / 1000) + 1)[:len(x)]; uv = np.pad(uv, (0, len(x) - len(uv))); mask = sosfilt(sos('lowpass', 40, 1), uv).clip(0, 1)
    return (y * mask + x * (1 - mask)).astype(np.float32)   # глухие участки (согласные/дыхание) остаются исходными


def apply_chain(x, P, bpm, k0=None, scale=None, hook=None, log=lambda *a: None, clean_chain=False):
    """x — сухой голос (моно, SR, подогнан по времени). -> dict(vox стерео, dbl стерео, dry_chain моно (до посылок), rt)"""
    x = np.asarray(x, np.float32); n = len(x); rs = np.random.RandomState(7); c = P['c']
    if clean_chain:   # порядок по гайду: ФВЧ 80–120 -> вырез 200–400 -> присутствие/воздух -> компрессор 1.5–3:1 медленная атака (+лёгкий второй) -> ревер/дилей на посылках, низкий возврат с ФВЧ
        P = dict(P, hp_hz=105 + 45 * c['lofi'], rev_rt=min(P['rev_rt'], 1.6), rev_wet=min(P['rev_wet'], .14), dly_wet=min(P['dly_wet'], .20), comp_ratio=min(P['comp_ratio'], 3.))
    x = deess_dyn(x, .35)                                                       # шипящие до искажений
    if k0 is not None and P['tune'] > .12 and scale: x = autotune_world(x, k0, scale, P['tune'], P['fshift'])
    if c['lofi'] > .08: x = wobble(x, P['wow_ms'], seed=2)
    x = sosfilt(sos('highpass', P['hp_hz'], 2), x)
    x = parallel_dist(x, P)
    if clean_chain: x = shelf(x, 300, -2.5, 'peak', Q=1.0)
    x = shelf(x, 3000, P['pres_db'], 'peak', Q=.8); x = shelf(x, 5500, P['shelf_db'], 'high'); x = deess_dyn(x, P['deess'])
    if clean_chain and P['lp_hz'] > 11000: x = shelf(x, 10000, 1.5, 'high')
    x = sosfilt(sos('lowpass', min(P['lp_hz'], 19000), 2), x)
    tmp = '/tmp/va_%d.wav' % os.getpid(); sf.write(tmp, x, SR, subtype='FLOAT'); tmp2 = tmp + '.o.wav'
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', tmp, '-af', (('acompressor=threshold=-24dB:ratio=%.2f:attack=18:release=%.0f:makeup=2,acompressor=threshold=-30dB:ratio=1.5:attack=30:release=250:makeup=1.5,alimiter=limit=0.9:level=disabled' % (P['comp_ratio'], float(np.clip(30000. / bpm, 80, 250)))) if clean_chain else 'acompressor=threshold=-26dB:ratio=%.2f:attack=4:release=70:makeup=3,alimiter=limit=0.9:level=disabled' % P['comp_ratio']), tmp2], check=True)
    x = sf.read(tmp2)[0].astype(np.float32); [os.remove(f) for f in (tmp, tmp2)]
    if clean_chain:   # контроль пиков голоса относительно СРЕДНЕГО уровня (крест-фактор ≤ ~12.5 дБ): медленная атака компрессора пропускает пики, без этого мастер-лимитер давит их вместе с битом
        H_ = int(.02 * SR); k_ = len(x) // H_; e_ = (x[:k_ * H_].reshape(k_, H_) ** 2).mean(1); act_ = e_ > e_.max() * 10 ** (-30 / 10); rms_ = float(np.sqrt(e_[act_].mean()))
        tmp = '/tmp/va_%d.wav' % os.getpid(); sf.write(tmp, x, SR, subtype='FLOAT'); tmp2 = tmp + '.o.wav'
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', tmp, '-af', 'alimiter=limit=%.4f:attack=5:release=50:level=disabled' % float(np.clip(rms_ * 10 ** (12.5 / 20), .0625, .9)), tmp2], check=True); x = sf.read(tmp2)[0].astype(np.float32); [os.remove(f) for f in (tmp, tmp2)]
    dry = x.copy()
    # маски фраз для посылок
    H = int(.02 * SR); k = n // H; e = 20 * np.log10(np.sqrt((x[:k * H].reshape(k, H) ** 2).mean(1)) + 1e-9); act = e > e.max() - 40; ph = np.zeros(n, np.float32); tails = np.zeros(n, np.float32)
    i = 0
    while i < k:
        if act[i]:
            j = i
            while j < k and (act[j] or (j + 1 < k and act[j + 1]) or (j + 2 < k and act[j + 2]) or (j + 3 < k and act[j + 3]) or (j + 5 < k and act[j + 5])): j += 1
            tails[max(0, (j - 18) * H):j * H] = 1; i = j
        else: i += 1
    tails = sosfilt(sos('lowpass', 15, 1), tails).clip(0, 1) * .85 + .15
    wet = reverb_ir(x, P['rev_rt'], P['rev_wet'], P['rev_pre'], damp=7000 - 3500 * c['lofi'])
    dL, dR = delay_send(x, bpm, P['dly_frac'], P['dly_fb'], P['dly_tone'], P['dly_wet'], tails)
    if clean_chain:   # возвраты посылок без низа (не мутят бас/808)
        hp3 = sos('highpass', 300, 2); wet = sosfilt(hp3, wet).astype(np.float32); dL = sosfilt(hp3, dL).astype(np.float32); dR = sosfilt(hp3, dR).astype(np.float32)
    L = x + wet + dL; R = x + wet + dR
    if c['lofi'] > .1:
        hiss = (sosfilt(sos('highpass', 2500, 2), rs.randn(n)) * 10 ** (P['hiss_db'] / 20)).astype(np.float32); L += hiss; R += np.roll(hiss, 11)
        if P['crackle'] > .01:
            cr = np.zeros(n, np.float32); pos = rs.choice(n, int(n / SR * 5 * P['crackle']) + 1, replace=False); cr[pos] = rs.randn(len(pos)) * .035; cr = sosfilt(sos('bandpass', [800, 7000], 2), cr).astype(np.float32); L += cr; R += np.roll(cr, 5)
    # дубль: расстройка +-cents через ресемпл небольшой величины + Haas, только на хуке (hook=(t0,t1)) и шире по ширине бита
    dbl = np.zeros((n, 2), np.float32)
    if hook:
        hl = hook if isinstance(hook[0], (tuple, list)) else [hook]   # один хук (t0,t1) или список хуков
        gate = np.zeros(n, np.float32)
        for h0, h1 in hl: gate[int(h0 * SR):int(h1 * SR)] = 1
        gate = sosfilt(sos('lowpass', 12, 1), gate).clip(0, 1)
        for sgn, ch in ((1, 0), (-1, 1)):
            r = 2 ** (sgn * P['dbl_cents'] / 1200); y = librosa.effects.pitch_shift(x.astype(np.float32), sr=SR, n_steps=sgn * P['dbl_cents'] / 100.) if False else np.interp(np.arange(n) * r, np.arange(n), x).astype(np.float32)
            d = int(P['dbl_haas_ms'] * SR / 1000 * (1 + ch)); y = np.concatenate([np.zeros(d, np.float32), y])[:n]; dbl[:, ch] = y * gate * 10 ** (P['dbl_db'] / 20)
    return dict(vox=np.stack([L, R], 1) + dbl, dry=dry, wet=wet)


# ---------------- согласие голос <-> бит ----------------
def voice_metrics(x):
    """голос (моно, до посылок): те же метрики, что у бита, по звучащим кадрам; грязь — тот же прокси"""
    sm = spec_metrics(x, voiced_only=True); sm['dirt_proxy'] = round(dirt_proxy(sm), 3); return sm


def thd_proxy(proc, dry):
    """добавленные гармоники: рост доли 3–10 кГц у обработанного против сухого при выровненном теле (<1.5 кГц), дБ + падение крест-фактора"""
    a = spec_metrics(proc, voiced_only=True); b = spec_metrics(dry, voiced_only=True); return dict(d_hf3_10=round(a['hf3_10'] - b['hf3_10'], 2), d_crest=round(b['crest'] - a['crest'], 2), d_flat=round(a['flat3_10'] - b['flat3_10'], 3))
