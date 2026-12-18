#!/usr/bin/env python3
"""Продюсерское сведение + мастер: голос чистый и впереди, грязь остаётся в бите.
python3 tools/pro_master.py --beat DIR(local_beat) --voice fitdry.wav --out out.mp3 [--dur 41.5] [--bars-pre 2]
        [--dip 4.5] [--duck 2] [--mid 6.5] [--lu 0.5] [--lufs -9.5] [--stems DIR]
Голос: ФВЧ 100, вырез 320, комп 4:1 -> 2:1, де-эссер 5-8 кГц, присутствие 3 кГц, воздух 10 кГц, параллельная сатурация,
посылки (ревер/дилей 1/8) с ФВЧ 300/ФНЧ 6 кГц. Бит: провал 1-4 кГц по огибающей голоса + сайдчейн выше 150 Гц (низ не трогаем).
Баланс: голос-бит 1-4 кГц >= mid дБ (как listen.py), голос по LUFS на ~lu LU выше/ниже бита. Мастер: ФВЧ 25, склейка 2:1/30 мс,
мягкий клиппер, лимитер, -9..-10 LUFS, true-peak <= -1."""
import os, sys, json, argparse, subprocess
import numpy as np, soundfile as sf, scipy.signal as ss, pyloudnorm as pl
import pedalboard as pb
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import voice_make as VM
SR = 44100


def lufs(x):
    x = x.T if x.ndim == 2 and x.shape[0] > x.shape[1] else x
    return pl.Meter(SR).integrated_loudness(x.T if x.ndim == 2 else x)


def bp(x, lo, hi, order=4):
    sos = ss.butter(order, [lo, hi], 'bandpass', fs=SR, output='sos'); return ss.sosfiltfilt(sos, x, axis=0)


def band_db(x, lo, hi, n=2048, hop=1024):
    m = x.mean(1) if x.ndim == 2 else x
    S = np.abs(np.stack([np.fft.rfft(np.hanning(n) * m[i:i + n]) for i in range(0, len(m) - n, hop)])) ** 2
    f = np.fft.rfftfreq(n, 1 / SR); k = (f >= lo) & (f < hi); return 10 * np.log10(S[:, k].sum(1) + 1e-12)


def env_follow(x, atk=.01, rel=.15, hop=441):
    """огибающая (RMS по hop) со сглаживанием атака/спад, интерполяция к сэмплам"""
    m = np.abs(x.mean(1) if x.ndim == 2 else x); n = len(m) // hop; r = np.sqrt((m[:n * hop].reshape(n, hop) ** 2).mean(1))
    ca, cr = np.exp(-hop / SR / atk), np.exp(-hop / SR / rel); o = np.zeros(n); s = 0.
    for i, v in enumerate(r): s = ca * s + (1 - ca) * v if v > s else cr * s + (1 - cr) * v; o[i] = s
    return np.interp(np.arange(len(m)), (np.arange(n) + .5) * hop, o)


def deess(x, lo=5000, hi=8000, thr_db=-30, ratio=3.):
    """динамический де-эссер: полоса 5-8 кГц ослабляется по превышению порога (по огибающей полосы)"""
    b = bp(x, lo, hi, 2); e = env_follow(b, .002, .04); ed = 20 * np.log10(e + 1e-9)
    gr = np.clip((ed - thr_db) * (1 - 1 / ratio), 0, 9); g = 10 ** (-gr / 20)
    return x - b * (1 - g)[:, None], float(gr.max()), float(np.percentile(gr[e > 1e-4], 90)) if (e > 1e-4).any() else 0.


def comp_gr(x, board_comp):
    y = board_comp(x.T.astype(np.float32), SR).T
    a, b = env_follow(x, .003, .05), env_follow(y, .003, .05); act = a > a.max() * .05
    return y, float(np.percentile(20 * np.log10((a[act] + 1e-9) / (b[act] + 1e-9)), 90))


def voice_chain(v, bpm, log, solo=False):
    v = v.astype(np.float32)
    pre = pb.Pedalboard([pb.HighpassFilter(100), pb.PeakFilter(320, -3.0, 1.0), pb.LowShelfFilter(200, 0, 1)])
    v = pre(v.T, SR).T
    env = env_follow(v, .01, .1); lv = 20 * np.log10(env[env > env.max() * .05] + 1e-9); p80 = np.percentile(lv, 80)
    # комп 1: быстрый 4:1, порог подбираем под GR ~7 дБ (p90)
    best = None
    for off in (0, -3, -6, -9, -12):
        c = pb.Compressor(threshold_db=p80 + off, ratio=4., attack_ms=3, release_ms=60); y, gr = comp_gr(v, c)
        best = (y, gr, p80 + off)
        if gr >= 6.: break
    v, gr1, th1 = best
    env = env_follow(v, .01, .1); lv = 20 * np.log10(env[env > env.max() * .05] + 1e-9)
    c2 = pb.Compressor(threshold_db=float(np.percentile(lv, 70)), ratio=2., attack_ms=10, release_ms=120); v, gr2 = comp_gr(v, c2)
    v, ds_max, ds_p90 = deess(v)
    post = pb.Pedalboard([pb.PeakFilter(3000, 3.0, .8), pb.HighShelfFilter(10000, 3.0, .7)]); v = post(v.T, SR).T
    # параллельная сатурация, слегка
    sat = pb.Pedalboard([pb.HighpassFilter(250), pb.Distortion(10)])(v.T.astype(np.float32), SR).T
    sat = sat * (np.std(v) / (np.std(sat) + 1e-9)); dry = v + .10 * sat
    # посылки: ФВЧ 300 / ФНЧ 6 кГц
    fil = pb.Pedalboard([pb.HighpassFilter(300), pb.LowpassFilter(6000)])
    rv = pb.Pedalboard([pb.Reverb(room_size=.22, damping=.65, wet_level=1., dry_level=0., width=1.)])
    dl = pb.Pedalboard([pb.Delay(delay_seconds=60. / bpm / 2, feedback=.18, mix=1.)])
    snd = fil(dry.T.astype(np.float32), SR)
    R = rv(snd, SR).T * 10 ** (-17 / 20); D = dl(snd, SR).T * 10 ** (-21 / 20) * (0. if solo else 1.)   # solo: без постоянного дилея (только комната + броски концов фраз)
    log(f'voice GR1 {gr1:.1f} dB (thr {th1:.1f}), GR2 {gr2:.1f}, deess max {ds_max:.1f}/p90 {ds_p90:.1f} dB')
    return dry, R + D, dict(gr1=round(gr1, 1), gr2=round(gr2, 1), deess_max=round(ds_max, 1))


def beat_dip(beat, vdry, dip, duck):
    """провал 1-4 кГц на dip дБ и сайдчейн выше 150 Гц на duck дБ по огибающей голоса; низ не трогаем"""
    e = env_follow(vdry, .01, .12); act = np.clip((20 * np.log10(e + 1e-9) - (20 * np.log10(e.max()) - 32)) / 8, 0, 1)
    low = ss.sosfiltfilt(ss.butter(4, 150, 'lowpass', fs=SR, output='sos'), beat, axis=0); hi = beat - low
    mid = bp(hi, 1000, 4000); rest = hi - mid
    gm = 10 ** (-(dip + duck) * act / 20); gr = 10 ** (-duck * act / 20)
    return low + mid * gm[:, None] + rest * gr[:, None], act


def measure(vx, bt):
    n = min(len(vx), len(bt)); v, b = vx[:n], bt[:n]
    vb, mb, vf = band_db(v, 1000, 4000), band_db(b, 1000, 4000), band_db(v, 80, 12000); k = min(len(vb), len(mb)); act = vf[:k] > np.percentile(vf, 95) - 35
    return float(np.median((vb[:k] - mb[:k])[act])), lufs(v) - lufs(b)


def true_peak(x):
    return float(20 * np.log10(np.abs(ss.resample_poly(x, 4, 1, axis=0)).max() + 1e-12))


def tp_limit(x, ceil_db=-1.1, win_ms=8.):
    """упреждающий лимитер по true-peak (4x): g = min-фильтр + скользящее среднее по тому же окну (<= требуемого усиления)"""
    from scipy.ndimage import minimum_filter1d, uniform_filter1d
    c = 10 ** (ceil_db / 20); up = np.abs(ss.resample_poly(x, 4, 1, axis=0)).max(1); p = up[:len(up) // 4 * 4].reshape(-1, 4).max(1)
    p = np.pad(p, (0, len(x) - len(p)), constant_values=0); g = np.minimum(1., c / (p + 1e-12)); L = int(win_ms * SR / 1000) | 1
    g = uniform_filter1d(minimum_filter1d(g, L, mode='nearest'), L, mode='nearest'); return x * g[:, None]


def master(mix, target, log):
    chain = pb.Pedalboard([pb.HighpassFilter(25), pb.Compressor(threshold_db=-14, ratio=2., attack_ms=30, release_ms=200)])
    m = chain(mix.T.astype(np.float32), SR).T
    g_db, thr = 0., -1.5
    for it in range(12):
        y = m * 10 ** (g_db / 20); y = np.tanh(y * .85) / .85 * 0.97   # мягкий клиппер
        y = tp_limit(y, -1.6)
        L = lufs(y); tp = true_peak(y); log(f'  it{it} g {g_db:.1f} thr {thr:.1f} L {L:.2f} tp {tp:.2f}')
        if abs(L - target) < .2 and tp <= -1.4: break
        g_db += (target - L) * .9
    if tp > -1.4: y = y * 10 ** ((-1.45 - tp) / 20); tp = true_peak(y)
    log(f'master lufs {lufs(y):.2f} tp {tp:.2f} gain {g_db:.1f}'); return y


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--beat', required=True); ap.add_argument('--voice', required=True); ap.add_argument('--out', required=True)
    ap.add_argument('--dur', type=float, default=41.5); ap.add_argument('--bars-pre', type=int, default=2)
    ap.add_argument('--dip', type=float, default=4.5); ap.add_argument('--duck', type=float, default=2.); ap.add_argument('--mid', type=float, default=6.5)
    ap.add_argument('--lu', type=float, default=.5); ap.add_argument('--lufs', type=float, default=-9.5); ap.add_argument('--stems', default=None); ap.add_argument('--solo', action='store_true')
    a = ap.parse_args(); log = lambda s: print(s, flush=True)
    w = VM.load_beat(a.beat, a.bars_pre, a.dur); beat = w.beat.astype(np.float64)
    v, sr = sf.read(a.voice, always_2d=True); assert sr == SR; v = v.mean(1, keepdims=True).repeat(2, 1) if v.shape[1] == 1 else v
    n = len(beat); v = np.pad(v, ((0, max(0, n - len(v))), (0, 0)))[:n]
    dry, snd, vi = voice_chain(v, w.bpm, log, a.solo); vox = dry + snd
    bt, act = beat_dip(beat, dry, a.dip, a.duck)
    # уровень голоса: сначала по LU (lu), затем проверка 1-4 кГц; если 1-4 < mid — поднимаем голос до LU <= lu+1.5
    g = 0.; mid_d, lu_d = measure(vox, bt)
    g = a.lu - lu_d; mid_d2, lu_d2 = measure(vox * 10 ** (g / 20), bt)
    if mid_d2 < a.mid:
        g2 = g + (a.mid - mid_d2); mid_d3, lu_d3 = measure(vox * 10 ** (g2 / 20), bt)
        if lu_d3 <= a.lu + 1.5: g, mid_d2, lu_d2 = g2, mid_d3, lu_d3
        else: g = g + min(a.mid - mid_d2, a.lu + 1.5 - lu_d2); mid_d2, lu_d2 = measure(vox * 10 ** (g / 20), bt)
    vox = vox * 10 ** (g / 20); log(f'voice gain {g:.1f} dB -> 1-4k {mid_d2:.1f} dB, LU diff {lu_d2:.1f}')
    pre = vox + bt; fin = master(pre, a.lufs, log)
    k = fin.shape[0] / pre.shape[0]; gm = np.sqrt((fin ** 2).mean() / ((pre ** 2).mean() + 1e-12))
    sf.write(a.out + '.wav', fin, SR, subtype='PCM_24')
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', a.out + '.wav', '-b:a', '256k', a.out], check=True); os.remove(a.out + '.wav')
    if a.stems:
        os.makedirs(a.stems, exist_ok=True)
        for nm, x in (('vox', vox * gm), ('beat', bt * gm)):
            sf.write(f'{a.stems}/{nm}.wav', x, SR, subtype='PCM_24')
    rep = dict(voice=vi, gain_db=round(g, 1), mid_1_4k_db=round(mid_d2, 1), lu_diff=round(lu_d2, 1), lufs=round(lufs(fin), 2), tp=round(true_peak(fin), 2), clips=int((np.abs(fin) >= .999).any(1).sum()))
    log(json.dumps(rep)); json.dump(rep, open(a.out + '.json', 'w'))


if __name__ == '__main__': main()
