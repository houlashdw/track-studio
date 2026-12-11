"""voxstyle: голос как ИНСТРУМЕНТ, а не диктовка. Сырьё — озвучка (речь, сгенерированный голос) + события бита локалки (тоника/лад/лид/808/кик/снейр).
Четыре стиля, каждый -> vox.wav (стерео, уже обработан) в окне 30-35 с (2 такта перед куплетом + куплет 8 + хук 8 + такт после) и сведение ext_track.finish_mix:
  vocoder  — канальный вокодер (28 полос + шум для шипящих): модулятор = речь на сетке, несущая = пилы-унисон из лада бита (хук — мелодия лида, куплет — аккорды по корням 808);
  hardtune — WORLD: нота на слог по ладу, tune 1.0, формант-сдвиг, октавные дубли, статтер/тейп-стоп на концах фраз, воздух, ширина;
  chops    — нарезка слогов (WORLD, формантный сэмплер): высота = нота лида/808, плак-огибающая, гейт 1/16, реверс-свеллы, перекличка с 808;
  lofi     — шёпот (шумовой вокодер) + тихая лента-речь (ФНЧ, биткраш, wow/flutter, шум), вдох перед фразами, глубокий реверс-ревер, дилей.
Тексты не хранятся: pick/song читаются из файлов вне репо. Reaper локально не нужен (цепочка — numpy/ffmpeg + ext_track.finish_mix); стемы пригодны для tools/reapermix_cli.py."""
import os, sys, json, subprocess, shutil, hashlib, math
import numpy as np, soundfile as sf, librosa
from scipy.signal import butter, sosfilt, fftconvolve

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import rapfit as R, rapmel as RM, ext_track, track

SR = R.SR


# ---------- общее: бит, окно, план посадки речи ----------
class Ctx: pass


def load_ctx(beat_dir, pick, song, work, pre_bars=2, post_bars=1):
    c = Ctx(); c.work = work; os.makedirs(work, exist_ok=True)
    c.ev = json.load(open(os.path.join(beat_dir, 'beat_events.json'))); c.bi = json.load(open(os.path.join(beat_dir, 'beat_info.json')))
    c.grid = R.Grid(c.ev); c.bpm = c.grid.bpm; c.bar = c.grid.bar
    c.pick = json.load(open(pick)); c.song = json.load(open(song))
    secs = c.grid.sections; sv = next(s for s in secs if s[0] == 'verse'); sh = next(s for s in secs if s[0] == 'hook' and s[1] >= sv[2] - 1e-3)
    c.sv, c.sh = sv, sh; c.w0 = sv[1] - pre_bars * c.bar; c.w1 = sh[2] + post_bars * c.bar
    c.k0, c.md, c.mname = ext_track.key_from_info(c.bi); c.scale = RM.scale_for(c.mname)
    b, c.bsr = sf.read(os.path.join(beat_dir, 'beat.wav'), always_2d=True); assert c.bsr == SR
    c.beat_full = b.astype(np.float32); c.bdur = len(b) / SR
    c.i0, c.i1 = int(round(c.w0 * SR)), int(round(c.w1 * SR)); c.n = c.i1 - c.i0
    c.an = {}
    return c


def analyze_lines(c, ids=None):
    for lid, p in c.pick.items():
        if ids and lid not in ids: continue
        c.an[lid] = R.analyze(p['file'], p['text'], None)
    return c.an


def plan_speech(c, pref_v=None, pref_h=None, gap_pen=.8):
    plan = []; cache = {}
    for name, t0, t1 in (c.sv, c.sh):
        lines = [(i, c.an[i]['syl']) for i in c.song[name]]
        items = R.plan_fixed(lines, c.grid, t0, pref=pref_h) if name == 'hook' else R.plan_section(lines, c.grid, t0, t1, cache, pref=pref_v, gap_pen=gap_pen)
        plan.append(dict(name=name, t0=t0, items=items))
    return plan


def crop(x, c):
    x = np.asarray(x, np.float32); x = x[c.i0:c.i1] if len(x) >= c.i1 else np.pad(x[c.i0:], (0, c.i1 - max(c.i0, len(x))) if x.ndim == 1 else ((0, c.i1 - len(x)), (0, 0)))
    return x


def mono(x): return x.mean(1) if x.ndim > 1 else x


def rel(c, t): return t - c.w0


def lead_notes(c, t0, t1):
    return [(rel(c, t), d, m, v) for t, d, m, v in c.ev['lead'] if t0 <= t < t1]


def bass_notes(c, t0, t1):
    return [(rel(c, t), d, m, v) for t, d, m, v in c.ev['b808'] if t0 <= t < t1]


# ---------- DSP-утилиты ----------
def bp(lo, hi, order=2, sr=SR): return butter(order, [lo, min(hi, sr * .45)], 'bandpass', fs=sr, output='sos')
def lp(f, order=2, sr=SR): return butter(order, f, 'lowpass', fs=sr, output='sos')
def hp(f, order=2, sr=SR): return butter(order, f, 'highpass', fs=sr, output='sos')


def rms_db(x): return 10 * np.log10(float(np.mean(np.square(x))) + 1e-12)


def fade_edges(x, ms=4):
    f = int(ms / 1000 * SR); x = x.copy()
    if len(x) > 2 * f: x[:f] *= np.linspace(0, 1, f); x[-f:] *= np.linspace(1, 0, f)
    return x


def pw_const(knots, n, sr=SR, ramp=.006):
    """кусочно-постоянная кривая: knots [(t, value)] (время с начала окна) -> массив n; переход за ramp секунд"""
    ts, vs = [0.], [knots[0][1]]
    for i in range(1, len(knots)):
        t, v = knots[i]; ts += [t, t + ramp]; vs += [vs[-1], v]
    return np.interp(np.arange(n) / sr, ts, vs).astype(np.float64)


def polyblep(t, dt):
    y = np.zeros_like(t); m = t < dt; x = t[m] / dt[m]; y[m] = x + x - x * x - 1
    m = t > 1 - dt; x = (t[m] - 1) / dt[m]; y[m] = x * x + x + x + 1
    return y


def saw_voice(midi, detune_cents=0., ph0=0.):
    f = 440. * 2 ** ((midi - 69 + detune_cents / 100.) / 12); dt = np.clip(f / SR, 1e-6, .45)
    ph = (np.cumsum(dt) + ph0) % 1.0
    return (2 * ph - 1 - polyblep(ph, dt)).astype(np.float32)


def reverb(x, rt=1.4, wet=.2, damp=6000, pre=.0, seed=1, ret_wet=False):
    """синтетический ревер: свёртка с затухающим шумом (L/R разные), -> стерео сухой+влажный, wet в долях по амплитуде"""
    x2 = x if x.ndim == 2 else np.stack([x, x], 1); n = int(rt * 1.15 * SR); t = np.arange(n) / SR; out = []; wets = []
    for ch in range(2):
        rs = np.random.RandomState(seed * 7 + ch); nz = rs.randn(n)
        ir = sosfilt(lp(damp), nz) * np.exp(-6.9 * t / rt) + sosfilt(lp(max(900, damp * .25)), rs.randn(n)) * np.exp(-6.9 * t / (rt * 1.7)) * .6
        ir[:int(.002 * SR)] *= np.linspace(0, 1, int(.002 * SR)); ir /= np.sqrt((ir ** 2).sum()) + 1e-9
        p = int(pre * SR); w = fftconvolve(x2[:, ch], ir)[:len(x2)]
        if p: w = np.concatenate([np.zeros(p), w])[:len(x2)]
        wets.append(w.astype(np.float32))
    W = np.stack(wets, 1)
    return (W * wet) if ret_wet else (x2 + W * wet).astype(np.float32)


def pingpong(x, bpm, frac=.1875, fb=.5, tone=3200, reps=6, wet=1.0):
    """эхо 3/16 по умолчанию: только влажный сигнал (стерео, пинг-понг), ФНЧ на каждом повторе"""
    m = mono(x); d = int(round(60. / bpm * 4 * frac * SR)); out = np.zeros((len(m), 2), np.float32)
    for k in range(1, reps + 1):
        sh = np.zeros_like(m); sh[d * k:] = (sosfilt(lp(tone, 1), m) * fb ** k)[:len(m) - d * k] if d * k < len(m) else 0
        out[:, k % 2] += sh
    return out * wet


def phrases(x, sr=SR, gap=.22, thr_db=-40., minlen=.15):
    H = int(.01 * sr); k = len(x) // H; r = 20 * np.log10(np.sqrt((x[:k * H].reshape(k, H) ** 2).mean(1)) + 1e-9)
    on = r > r.max() + thr_db; out = []; i = 0; g = int(gap / .01)
    while i < k:
        if on[i]:
            j = i
            while j < k and (on[j] or on[j:j + g].any()): j += 1
            if (j - i) * .01 >= minlen: out.append((i * .01, (j - 1) * .01))
            i = j
        else: i += 1
    return out


def ff(inp, out, af, ch=2):
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', inp, '-af', af, '-ac', str(ch), '-c:a', 'pcm_s24le', out], check=True)


def wr(path, x): sf.write(path, np.asarray(x, np.float32), SR, subtype='PCM_24'); return path


def stereo(x): return x if x.ndim == 2 else np.stack([x, x], 1)


def haas_width(x, ms=11., db=-3.):
    """мягкая ширина: правый канал — задержанный (ms) и ослабленный, высокие частоты шире"""
    m = mono(x); d = int(ms / 1000 * SR); r = np.zeros_like(m); r[d:] = m[:len(m) - d] * 10 ** (db / 20)
    return np.stack([m, r], 1).astype(np.float32)


# ---------- WORLD ----------
class WorldStem:
    def __init__(self, x, sr=SR, fp=5.0, floor=70, ceil=700):
        import pyworld as pw
        self.pw = pw; self.sr = sr; self.fp = fp; x = np.asarray(x, np.float64)
        f0, t = pw.harvest(x, sr, f0_floor=floor, f0_ceil=ceil, frame_period=fp); self.f0 = pw.stonemask(x, f0, t, sr); self.t = t
        self.sp = pw.cheaptrick(x, self.f0, t, sr); self.ap = pw.d4c(x, self.f0, t, sr); self.n = len(x)

    @staticmethod
    def fshift_sp(sp, ratio):
        if abs(ratio - 1) < 1e-3: return sp
        nb = sp.shape[1]; src = np.arange(nb) / ratio; i0 = np.clip(np.floor(src).astype(int), 0, nb - 1); i1 = np.clip(i0 + 1, 0, nb - 1); w = np.clip(src - i0, 0, 1)
        return sp[:, i0] * (1 - w) + sp[:, i1] * w

    def synth(self, f0=None, fshift=1., sp=None, ap=None):
        f0 = self.f0 if f0 is None else f0; sp = self.sp if sp is None else sp; ap = self.ap if ap is None else ap
        y = self.pw.synthesize(np.ascontiguousarray(f0, np.float64), np.ascontiguousarray(self.fshift_sp(sp, fshift)), np.ascontiguousarray(ap), self.sr, self.fp)
        return y.astype(np.float32)


# ---------- A. вокодер ----------
def vocoder(mod, carL, carR, noise, nb=28, f_lo=90., f_hi=9500., comp=.72):
    """канальный вокодер: речь -> огибающие полос; несущие L/R (пилы), шум в шипящих (полосы > 3 кГц по доле «глухого»)"""
    e = np.geomspace(f_lo, f_hi, nb + 1); m0 = np.append(mod[0], mod[1:] - .93 * mod[:-1]).astype(np.float32)   # предыскажение
    def env_of(sig, f):
        return np.maximum(sosfilt(lp(f, 2), np.abs(sig)), 0)
    hi = env_of(sosfilt(bp(4000, 9500), m0), 90); lo = env_of(sosfilt(bp(150, 1100), m0), 90)
    u = np.clip((hi / (lo + 3e-4) - .35) / .9, 0, 1); u = sosfilt(lp(70, 1), u).clip(0, 1)
    outL = np.zeros(len(mod), np.float32); outR = np.zeros(len(mod), np.float32)
    gmax = 0.
    envs = []
    for i in range(nb):
        lo_, hi_ = e[i], e[i + 1]; s = bp(lo_, hi_, 2); mb = sosfilt(s, m0); fe = float(np.clip(lo_ * .45, 35, 110)); en = env_of(mb, fe) * 1.57; envs.append(en)
        gmax = max(gmax, float(np.percentile(en, 99)))
    for i in range(nb):
        lo_, hi_ = e[i], e[i + 1]; s = bp(lo_, hi_, 2); en = envs[i]; en = (en / (gmax + 1e-9)) ** comp
        cl = sosfilt(s, carL); cr = sosfilt(s, carR); nz = sosfilt(s, noise)
        cl = cl / (np.sqrt(np.mean(cl ** 2)) + 1e-9); cr = cr / (np.sqrt(np.mean(cr ** 2)) + 1e-9); nz = nz / (np.sqrt(np.mean(nz ** 2)) + 1e-9)
        if lo_ >= 3000:
            ww = u * (1.0 if lo_ >= 4500 else .7); cl = cl * (1 - ww) + nz * ww * 1.1; cr = cr * (1 - ww) + nz * ww * 1.1
        outL += en * cl; outR += en * cr
    return outL, outR


def chord_for_bar(c, tb0, tb1):
    """корень по 808 в такте (взвешено по длительности), триада по ладу бита -> MIDI-голоса"""
    pcs = {}
    for t, d, m, v in c.ev['b808']:
        if tb0 <= t < tb1: pcs[int(m) % 12] = pcs.get(int(m) % 12, 0) + d * v
    root = max(pcs, key=pcs.get) if pcs else c.k0 if c.k0 is not None else 0
    sc = c.scale; rr = (root - c.k0) % 12; ri = min(range(len(sc)), key=lambda i: min((sc[i] - rr) % 12, (rr - sc[i]) % 12))
    root = (c.k0 + sc[ri]) % 12   # корень — ближайшая ступень лада (808 иногда уходит из лада)
    thd = (sc[(ri + 2) % len(sc)] - sc[ri]) % 12; fif = (sc[(ri + 4) % len(sc)] - sc[ri]) % 12; sev = (sc[(ri + 6) % len(sc)] - sc[ri]) % 12
    r = 48 + ((root - 48) % 12); return [r, r + thd, r + fif, r + 12, r + 12 + thd, r + 12 + sev]


def fold(m, lo, hi):
    while m < lo: m += 12
    while m > hi: m -= 12
    return m


def carrier_a(c):
    """несущая вокодера: куплет — аккорды по тактам (корни 808), хук — мелодия лида (легато, унисон) + аккорд тише"""
    n = c.n; nbar = int(math.ceil((c.w1 - c.w0) / c.bar)); hk0 = rel(c, c.sh[1]); hk1 = rel(c, c.sh[2])
    chords = [chord_for_bar(c, c.w0 + b * c.bar, c.w0 + (b + 1) * c.bar) for b in range(nbar)]
    voices = []
    for vi in range(6):
        knots = [(0., chords[0][vi])] + [(b * c.bar, chords[b][vi]) for b in range(1, nbar)]; voices.append(pw_const(knots, n))
    ln = lead_notes(c, c.sh[1], c.sh[2] + c.bar); lk = [(0., fold(float(ln[0][2]), 57, 76))]
    for t, d, m, v in ln: lk.append((t, fold(float(m), 57, 76)))
    lead = pw_const(sorted(lk), n)
    ghook = np.zeros(n); i0, i1 = int(hk0 * SR), int(min(hk1 + c.bar, n / SR) * SR); ghook[i0:i1] = 1.; ghook = sosfilt(lp(25, 1), ghook).clip(0, 1)
    gch = 1 - .55 * ghook   # в хуке аккорд тише, лид ярче
    outs = []
    for ch, sgn in ((0, -1), (1, 1)):
        acc = np.zeros(n, np.float32)
        for vi, gv in ((0, 1.), (1, .85), (2, .85), (3, .6), (4, .5), (5, .4)):
            for dc in (-9, 0, 9): acc += saw_voice(voices[vi], dc + sgn * 3, ph0=.17 * vi) * (gv * .33 * gch).astype(np.float32)
        for dc, sub in ((-12, 0), (0, 0), (12, 0)):
            acc += saw_voice(lead, dc + sgn * 4, ph0=.3) * (.75 * ghook).astype(np.float32) * .45
        acc += saw_voice(lead - 12, sgn * 5, ph0=.6) * (.55 * ghook).astype(np.float32)
        outs.append(acc)
    return outs[0], outs[1]


def style_vocoder(c, work, log=print):
    an = analyze_lines(c); plan = plan_speech(c)
    vox, _, evs, _ = R.build_vox(plan, an, c.grid, c.bdur, work, double=None); sp = crop(vox, c)
    log('  речь на сетке: %.1f с' % (len(sp) / SR))
    cl, cr = carrier_a(c); nz = np.random.RandomState(3).randn(len(sp)).astype(np.float32)
    L, Rr = vocoder(sp, cl, cr, nz); dry = sosfilt(hp(3800), sp) * .22
    y = np.stack([L + dry, Rr + dry], 1); y *= 10 ** ((rms_db(sp[np.abs(sp) > .01]) - rms_db(y[np.abs(y) > .01])) / 20)
    wr(os.path.join(work, 'vox_raw.wav'), y)
    ff(os.path.join(work, 'vox_raw.wav'), os.path.join(work, 'vox_p.wav'), 'highpass=f=130,acompressor=threshold=-26dB:ratio=3:attack=5:release=80:makeup=3,equalizer=f=2800:t=q:w=1:g=2.5,treble=g=3:f=7500,alimiter=limit=0.9:level=disabled')
    v, _ = sf.read(os.path.join(work, 'vox_p.wav')); v = reverb(v.astype(np.float32), rt=1.1, wet=.16, damp=5500, pre=.012, seed=2)
    return v


# ---------- B. хардтюн / гиперпоп ----------
def stutter(x, t_end, bpm, reps=5, div=32, rise=1.09, decay=.82, gain=1.):
    """после t_end: повтор последнего кусочка (1/div ноты) reps раз с растущей скоростью"""
    sl = int(60. / bpm * 4 / div * SR); a = max(0, int(t_end * SR) - sl); seg = x[a:a + sl].copy()
    if len(seg) < sl // 2: return x
    y = np.zeros(len(x) + int(.6 * SR), np.float32); y[:len(x)] = x; pos = a + sl; g = gain
    for k in range(reps):
        r = rise ** k; idx = np.arange(0, len(seg) - 1, r); rs = np.interp(idx, np.arange(len(seg)), seg).astype(np.float32) * g; rs = fade_edges(rs, 2)
        y[pos:pos + len(rs)] = y[pos:pos + len(rs)] * 0 + rs if pos + len(rs) <= len(y) else y[pos:pos + len(rs)]; pos += sl; g *= decay
    return y[:len(x)]


def tapestop(x, t_end, dur=.28, gain=.9):
    a = int(t_end * SR) - int(.04 * SR); n = int(dur * SR); seg = x[a:a + n]
    if len(seg) < n // 2: return x
    sp = np.linspace(1., .18, len(seg)); pos = np.cumsum(sp); pos = pos[pos < len(seg) - 1]; ts = np.interp(pos, np.arange(len(seg)), seg).astype(np.float32)
    ts *= np.linspace(1, 0, len(ts)) ** .7 * gain; y = x.copy(); b = int(t_end * SR) - int(.04 * SR); m = min(len(ts), len(y) - b); y[b:b + m] = ts[:m]; return y


def style_hardtune(c, work, log=print):
    an = analyze_lines(c); plan = plan_speech(c, pref_v=RM.make_pref('drill'), pref_h=RM.make_pref('sung'))
    sty = dict(tune_verse=1.0, tune_hook=1.0, flow=('drill', 'sung'), hold=True, vib=(9., 0., 0.), dbl_db=-5.)
    RM.R.SWING_ON = True
    vox, evs, minfo = RM.build_vox_mel(plan, an, c.grid, c.bdur, work, c.k0, c.scale, c.bpm, 1.0, 1.0, reg=62, seed=5, dbl_hook=False, log=log, throws=False, style=sty)
    main, _ = sf.read(os.path.join(work, 'vox_main.wav')); main = crop(main.astype(np.float32), c)
    log('  WORLD-стем %.1f с, нот в хуке/куплете: %d' % (len(main) / SR, sum(len(q) for q in minfo['notes'])))
    W = WorldStem(main); hk0, hk1 = rel(c, c.sh[1]), rel(c, c.sh[2]); n = len(main)
    mhook = np.zeros(n, np.float32); mhook[int(hk0 * SR):int(hk1 * SR + 1.5 * SR)] = 1; mhook = sosfilt(lp(30, 1), mhook).clip(0, 1)
    voiced = W.f0 > 0
    lead = W.synth(fshift=1.10)[:n]    # слегка «светлее»: формант +10 %
    up = W.synth(f0=W.f0 * 2, fshift=1.30)[:n]; dn = W.synth(f0=W.f0 * .5, fshift=.84)[:n]
    dL = W.synth(f0=W.f0 * 2 ** (.14 / 12), fshift=1.12)[:n]; dR = W.synth(f0=W.f0 * 2 ** (-.14 / 12), fshift=1.08)[:n]
    pad = lambda y: np.pad(y, (0, max(0, n - len(y))))[:n]
    lead, up, dn, dL, dR = map(pad, (lead, up, dn, dL, dR))
    gdb = lambda d: 10 ** (d / 20)
    L = lead + dL * gdb(-6) * (.4 + .6 * mhook) + up * gdb(-8.5) * mhook + dn * gdb(-9.5) * mhook
    Rr = lead + dR * gdb(-6) * (.4 + .6 * mhook) + up * gdb(-8.5) * mhook * .8 + dn * gdb(-9.5) * mhook
    # Haas-ширина: правый — чуть позже
    d_ = int(.009 * SR); Rr = np.concatenate([np.zeros(d_), Rr])[:n]
    y = np.stack([L, Rr], 1).astype(np.float32); y *= 10 ** ((rms_db(main[np.abs(main) > .01]) - rms_db(y[np.abs(y) > .01])) / 20)
    # статтер / тейп-стоп на концах фраз
    ph = phrases(mono(y), gap=.2); nst = 0
    for i, (a, b) in enumerate(ph):
        hook = b >= hk0 - .1 and b <= hk1 + c.bar
        if i % 2 == 0 or hook:
            for ch in (0, 1):
                col = y[:, ch].copy()
                col = stutter(col, b + .03, c.bpm, reps=5 if hook else 3, div=32 if hook else 16, rise=1.10 if hook else 1.0, decay=.8, gain=.95) if (hook and i % 2 == 0) or (not hook and i % 4 == 0) else tapestop(col, b + .03, .3 if hook else .22)
                y[:, ch] = col
            nst += 1
    log('  фраз %d, глитч-концов %d' % (len(ph), nst))
    wr(os.path.join(work, 'vox_raw.wav'), y)
    ff(os.path.join(work, 'vox_raw.wav'), os.path.join(work, 'vox_p.wav'),
       'highpass=f=150,acompressor=threshold=-27dB:ratio=3.5:attack=3:release=60:makeup=3,equalizer=f=3200:t=q:w=1:g=3.5,asoftclip=type=tanh:param=1.25,treble=g=6:f=9500,equalizer=f=14000:t=q:w=.8:g=2.5,alimiter=limit=0.9:level=disabled')
    v, _ = sf.read(os.path.join(work, 'vox_p.wav')); v = v.astype(np.float32)
    v = reverb(v, rt=1.0, wet=.2, damp=7000, pre=.01, seed=4)
    snd = pingpong(mono(v) * (np.interp(np.arange(len(v)) / SR, [0, hk0 - .01, hk0, hk1 + 1], [.3, .3, 1, 1])), c.bpm, .1875, .5, 4200, 5, wet=.33)
    return (v + snd).astype(np.float32)


# ---------- C. вокал-чопы ----------
def grains(c, log=print):
    """зёрна: слоги озвучки -> WORLD-анализ (кадры sp/ap, f0) + кадр-«якорь» гласной для удержания"""
    G = []
    for lid, a in c.an.items():
        x = a['x']
        for q in a['syl']:
            s0 = max(0., q['a'] - .02); s1 = min(q['e'] + .02, q['v'] + .34); seg = x[int(s0 * SR):int(s1 * SR)]
            if len(seg) < int(.11 * SR) or (q['e'] - q['v']) < .06: continue
            try:
                W = WorldStem(seg, floor=70, ceil=650)
            except Exception: continue
            v = W.f0 > 0
            if v.sum() < 8: continue
            en = np.log(W.sp.sum(1) + 1e-12); idx = np.where(v)[0]; mid = idx[len(idx) // 3: max(len(idx) // 3 + 1, 2 * len(idx) // 3)]
            h = int(mid[np.argmax(en[mid])]); G.append(dict(W=W, hold=h, lid=lid, stress=bool(q['stress']), dur=len(seg) / SR, med=float(np.median(W.f0[v]))))
    log('  зёрен: %d из %d линий' % (len(G), len(c.an))); return G


def chop(g, midi, dur, fshift=1., scoop=1.2, kind='pluck', tau=None):
    """зерно -> нота: f0 = midi (с коротким заездом снизу), гласная удерживается до dur, плак-огибающая"""
    W = g['W']; N = len(W.f0); h = g['hold']; fpr = W.fp / 1000.; extra = max(0, int((dur - N * fpr) / fpr))
    idx = np.concatenate([np.arange(0, h + 1), np.full(extra, h), np.arange(h + 1, N)]); f_t = 440. * 2 ** ((midi - 69) / 12)
    t = np.arange(len(idx)) * fpr; cents = np.where(t < .035, -scoop * (1 - t / .035), 0.) + np.where(t > .14, .06 * np.sin(2 * np.pi * 5.6 * (t - .14)) * np.clip((t - .14) / .1, 0, 1), 0)
    f0 = np.where(W.f0[idx] > 0, f_t * 2 ** (cents / 12), 0.); y = W.synth(f0=f0, fshift=fshift, sp=W.sp[idx], ap=W.ap[idx])
    n = int(dur * SR + .12 * SR); y = y[:n]
    tt = np.arange(len(y)) / SR; tau = tau or float(np.clip(dur * .8, .09, .5))
    env = np.minimum(1, tt / .004) * (np.exp(-tt / tau) if kind == 'pluck' else np.minimum(1, np.maximum(0, (dur + .06 - tt) / .06)))
    return fade_edges((y * env).astype(np.float32), 3)


def gate16(y, bpm, t_off, pat=(1, 0, 1, 1)):
    """ритмический гейт 1/16 (абсолютная сетка относительно начала окна), плавные края"""
    st = 60. / bpm / 4; t = (np.arange(len(y)) / SR + t_off) / st; k = np.floor(t).astype(int) % len(pat); g = np.array(pat, np.float32)[k]
    return y * sosfilt(lp(220, 1), g).clip(0, 1)


def style_chops(c, work, log=print):
    an = analyze_lines(c); G = grains(c, log); n = c.n; bar = c.bar; st = 60. / c.bpm / 4
    rs = np.random.RandomState(11); cache = {}
    def render(gi, midi, dur, fs, kind='pluck'):
        k = (gi, int(round(midi)), round(dur, 2), round(fs, 2), kind)
        if k not in cache: cache[k] = chop(G[gi], midi, dur, fs, kind=kind)
        return cache[k]
    vowels = sorted(range(len(G)), key=lambda i: -(G[i]['dur'] + (.1 if G[i]['stress'] else 0)))
    pool = vowels[:max(8, min(24, len(vowels)))]
    L = np.zeros(n, np.float32); Rr = np.zeros(n, np.float32); hk0, hk1 = rel(c, c.sh[1]), rel(c, c.sh[2]); vs0, vs1 = rel(c, c.sv[1]), rel(c, c.sv[2]); ntr = 0; trig = []
    lead = lead_notes(c, c.w0, c.w1); bass = bass_notes(c, c.w0, c.w1); bt = np.array([b[0] for b in bass])
    def put(y, t, pan, gain):
        i = int(round(t * SR)); m = min(len(y), n - i)
        if m <= 0: return
        L[i:i + m] += y[:m] * gain * (1 - max(0, pan)); Rr[i:i + m] += y[:m] * gain * (1 + min(0, pan))
    for t, d, m, v in lead:
        if t < vs0 - .05: continue
        inh = hk0 - .02 <= t < hk1
        if not inh and (d < .19 or t >= vs1): continue
        if inh and d < .09: continue
        close808 = len(bt) and np.min(np.abs(bt - t)) < .06
        midi = fold(float(m), 59, 77); slot = int(round((t - hk0) / st)) if inh else int(round(t / st))
        gi = pool[(slot // 2 + (3 if inh else 0)) % len(pool)] if (slot % 2 == 0) else pool[(slot * 5 + 1) % len(pool)]
        dur = max(.1, min(d * .95, .5)) if inh else min(d, .35)
        y = render(gi, midi, dur, 1.12 if inh else 1.0)
        if inh and dur >= .28: y = gate16(y, c.bpm, t, (1, 0, 1, 1) if (slot // 16) % 2 == 0 else (1, 1, 0, 1))
        pan = ((-1) ** (slot // 2)) * .35; put(y, t, pan, (1.0 if inh else .6)); trig.append(('lead', round(t, 2), midi)); ntr += 1
        if inh and v > .7: put(render(pool[(slot // 2 + 5) % len(pool)], midi + 12, min(dur, .3), 1.35), t + .004, -pan, .38)   # октавная надстройка на акцентах
    # 808-перекличка: чоп на корне 808 (октавой-двумя выше) там, где не играет лид
    ln = np.array([l[0] for l in lead]) if lead else np.array([100.])
    for t, d, m, v in bass:
        if t < vs0 - .05 or t >= hk1 + .3 or d < .19: continue
        if np.min(np.abs(ln - t)) < .07: continue
        inh = t >= hk0 - .02; slot = int(round(t / st)); gi = vowels[(slot // 3) % min(10, len(vowels))]
        y = render(gi, float(m) + 24, min(d * 1.1, .45), .95 if not inh else 1.0); put(y, t, .0, .8 if inh else .55); trig.append(('808', round(t, 2), float(m) + 24)); ntr += 1
    # реверс-свеллы: перед хуком и в хвосте хука (обратный ревер)
    for tb, mid, dur in ((hk0, fold(float(lead_notes(c, c.sh[1], c.sh[1] + .5)[0][2]) if lead_notes(c, c.sh[1], c.sh[1] + .5) else 70, 60, 74), 1.1), (hk0 + 4 * bar, 69, .8), (hk1, 66, 1.0)):
        sw = render(vowels[0], mid, .55, 1.05, kind='gate'); sw = np.concatenate([sw, np.zeros(int(dur * SR))])[:int((dur + .1) * SR)]
        wv = reverb(sw, rt=dur + .5, wet=1.0, damp=5200, seed=int(tb * 10) % 97, ret_wet=True); wv = wv[::-1] * np.linspace(0, 1, len(wv))[:, None] ** 1.6
        i = int(round((tb - .0) * SR)) - len(wv)
        if i >= 0 and i + len(wv) <= n: L[i:i + len(wv)] += wv[:, 0] * .5; Rr[i:i + len(wv)] += wv[:, 1] * .5
    log('  чопов: %d (лид+808), уникальных рендеров %d' % (ntr, len(cache)))
    y = np.stack([L, Rr], 1); json.dump(trig, open(os.path.join(work, 'chop_trig.json'), 'w'))
    wr(os.path.join(work, 'vox_raw.wav'), y)
    ff(os.path.join(work, 'vox_raw.wav'), os.path.join(work, 'vox_p.wav'), 'highpass=f=140,acompressor=threshold=-24dB:ratio=3:attack=4:release=70:makeup=3,equalizer=f=2900:t=q:w=1:g=3,asoftclip=type=tanh:param=1.2,treble=g=3:f=8000,alimiter=limit=0.9:level=disabled')
    v, _ = sf.read(os.path.join(work, 'vox_p.wav')); v = v.astype(np.float32)
    v = reverb(v, rt=1.3, wet=.18, damp=6000, pre=.015, seed=6)
    snd = pingpong(mono(v), c.bpm, .1875, .45, 3500, 4, wet=.22)
    return (v + snd).astype(np.float32)


# ---------- D. лофай / шёпот ----------
def crush(x, bits=8, div=4):
    y = np.repeat(x[::div], div)[:len(x)]; q = 2 ** (bits - 1); return (np.round(y * q) / q).astype(np.float32)


def wobble(x, depth_ms=1.6, f=.55, flut_ms=.35, ff_=6.1, seed=0):
    t = np.arange(len(x)) / SR; d = (depth_ms * np.sin(2 * np.pi * f * t + seed) + flut_ms * np.sin(2 * np.pi * ff_ * t + 1.3 * seed)) / 1000. * SR
    return np.interp(np.arange(len(x)) + d, np.arange(len(x)), x).astype(np.float32)


def style_lofi(c, work, log=print):
    an = analyze_lines(c); plan = plan_speech(c)
    vox, _, evs, _ = R.build_vox(plan, an, c.grid, c.bdur, work, double=None); sp = crop(vox, c); n = len(sp); rs = np.random.RandomState(9)
    # (1) шёпот: шумовой вокодер, 32 полосы
    nz = rs.randn(n).astype(np.float32); wl, wr_ = vocoder(sp, nz, rs.randn(n).astype(np.float32), rs.randn(n).astype(np.float32), nb=32, f_lo=120., f_hi=9000., comp=.62)
    wh = np.stack([wl, wr_], 1); wh *= 10 ** ((rms_db(sp[np.abs(sp) > .01]) - rms_db(wh[np.abs(wh) > .01])) / 20)
    # (2) тихая речь на ленте: ФНЧ 3,3 кГц, биткраш 8 бит/11 кГц, wow/flutter, насыщение
    t1 = sosfilt(hp(220), sosfilt(lp(3300, 3), sp)); t1 = crush(t1, 8, 4); t1 = wobble(t1, seed=1.0); t1 = np.tanh(t1 * 2.2) / 1.6
    # (3) вдох перед фразами: полосовой шум 1,5-7 кГц, свелл 0,28 с
    ph = phrases(sp, gap=.35, thr_db=-42.); br = np.zeros(n, np.float32); nb_ = sosfilt(bp(1500, 7000), rs.randn(n)).astype(np.float32) * 6
    for a, b in ph:
        s = int(max(0, a - .34) * SR); e = int(max(.02, a - .03) * SR); m = e - s
        if m > 100: br[s:e] += nb_[s:e] * np.hanning(2 * m)[:m] ** 1.5 * .22
    # (4) реверс-ревер: фраза задом наперёд -> ревер -> обратно (свелл перед строкой)
    rv = np.zeros((n, 2), np.float32)
    for a, b in ph:
        s = int(max(0, a - .1) * SR); e = int(min(n / SR, b + .05) * SR); seg = sp[s:e]
        w = reverb(seg[::-1].copy(), rt=2.2, wet=1.0, damp=3800, seed=int(a * 7) % 50, ret_wet=True)[::-1]
        w = w[::1] * np.linspace(.2, 1, len(w))[:, None]; a0 = max(0, s - int(.9 * SR)); sh = s - a0; dd = len(w) + sh
        # хвост обратного ревера кладём ПЕРЕД фразой
        st_ = max(0, s - len(w)); w2 = w[len(w) - (s - st_):]; rv[st_:s] += w2 * .6
    mix = wh * .85 + stereo(t1) * .55 + stereo(br) * 1.0 + rv * .55
    hiss = (sosfilt(hp(2500), rs.randn(n)) * 10 ** (-48 / 20)).astype(np.float32); crk = np.zeros(n, np.float32); pos = rs.choice(n, int(n / SR * 7), replace=False); crk[pos] = rs.randn(len(pos)) * .05
    mix = mix + stereo(hiss + crk)
    wr(os.path.join(work, 'vox_raw.wav'), mix)
    ff(os.path.join(work, 'vox_raw.wav'), os.path.join(work, 'vox_p.wav'), 'highpass=f=160,lowpass=f=7500,acompressor=threshold=-28dB:ratio=3:attack=8:release=140:makeup=4,equalizer=f=900:t=q:w=1:g=-1.5,asoftclip=type=tanh:param=1.2,alimiter=limit=0.9:level=disabled')
    v, _ = sf.read(os.path.join(work, 'vox_p.wav')); v = v.astype(np.float32)
    dly = pingpong(mono(v), c.bpm, .1875, .55, 2200, 6, wet=.45); v = reverb(v, rt=3.8, wet=.42, damp=3600, pre=.03, seed=8)
    return (v + dly).astype(np.float32)


STYLES = dict(vocoder=style_vocoder, hardtune=style_hardtune, chops=style_chops, lofi=style_lofi)
VOX_MID = dict(vocoder=4.5, hardtune=5.0, chops=4.0, lofi=1.5)   # цель «голос − бит» в 1–4 кГц, дБ (шёпот — атмосфера, тише)


def run(style, beat_dir, pick, song, out, target=-9.3, log=print):
    os.makedirs(out, exist_ok=True); work = out; c = load_ctx(beat_dir, pick, song, work)
    log('окно %.1f–%.1f с (%.1f с), тоника pc %s, лад «%s», %.0f bpm' % (c.w0, c.w1, c.w1 - c.w0, c.k0, c.mname, c.bpm))
    v = STYLES[style](c, work, log); b = crop(c.beat_full, c); n = min(len(b), len(v)); b, v = b[:n].copy(), v[:n]
    f = np.ones(n, np.float32); fo = int(.5 * SR); f[-fo:] = np.linspace(1, 0, fo); b *= f[:, None]   # бит: мягкий уход в конце окна
    W = lambda nme: os.path.join(out, nme); wr(W('beat.wav'), b); wr(W('vox.wav'), v)
    vv, g = ext_track.finish_mix(W, c.bpm, n / SR, target, -3.0, vox_mid=VOX_MID[style], log=log, chain=lambda i, o, bpm: shutil.copy(i, o), dip=7.0 if style != 'lofi' else 4.0, dip_stem=True, cap=3.0, tp_max=-1.0)
    rep = dict(style=style, fader=round(vv, 1), master_gain=round(g, 1), lufs=round(track.lufs(W('mix.mp3')), 1), dur=round(n / SR, 1), k0=c.k0, mode=c.mname)
    json.dump(rep, open(W('report.json'), 'w'), ensure_ascii=False, indent=1); return rep
