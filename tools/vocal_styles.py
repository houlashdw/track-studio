#!/usr/bin/env python3
"""Стилизация готового (чужого/сгенерированного) вокала поверх бита локалки: S1 hyper (авто-тюн/детюн/краш), S2 chops (чопы + вокодер), S3 lofi (плёнка).
python3 tools/vocal_styles.py <vocals.mp3> <beat_dir (local_beat.py)> <out_dir> --src-bpm 145 --shift 2 [--only S1,S2,S3]
Вокал: rubberband R2 (-F, без --fine) к bpm бита, сдвиг тональности, начало на такт 4 (после интро); бит: такты 0-20 + аутро (36-40). Тексты не нужны."""
import os, sys, json, subprocess, argparse, shutil, math
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'server', 'daw')); sys.path.insert(0, os.path.join(ROOT, 'server'))
import numpy as np, soundfile as sf, librosa
import voxstyle as V
from voxstyle import SR, mono, wr, stereo, reverb, pingpong, phrases, WorldStem, vocoder, saw_voice, pw_const, chord_for_bar, fold, lp, hp, bp, rms_db, fade_edges, stutter, tapestop, crush, wobble, ff, chop, gate16
from scipy.signal import sosfilt
import rapmel as RM, ext_track, track


class C: pass


def prep(vocals, beat_dir, work, src_bpm, shift, pre_bars=4, vox_bars=17, tail_bars=4, splice_bar=20, cut=None, breath=.15):
    c = C(); c.ev = json.load(open(os.path.join(beat_dir, 'beat_events.json'))); c.bi = json.load(open(os.path.join(beat_dir, 'beat_info.json')))
    c.bpm = float(c.bi['bpm']); c.bar = 240. / c.bpm; sx = c.bar / 16; c.k0, c.md, c.mname = ext_track.key_from_info(c.bi); c.scale = RM.scale_for(c.mname)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', vocals, '-ac', '1', '-ar', str(SR), os.path.join(work, 'v0.wav')], check=True)
    r = src_bpm / c.bpm; c.ton = None
    if cut is not None:   # обрезка до первого слова: cut = начало слова (с); перед ним микродыхание <= breath с на −10 дБ, fade-in 20 мс
        x0 = sf.read(os.path.join(work, 'v0.wav'))[0].astype(np.float32); st0 = max(0., cut - breath); x0 = x0[int(st0 * SR):].copy(); nb_ = int((cut - st0) * SR)
        gb = np.ones(len(x0), np.float32); gb[:nb_] = 10 ** (-10 / 20); ramp = int(.02 * SR); gb[max(0, nb_ - ramp):nb_] = np.linspace(10 ** (-10 / 20), 1, min(ramp, nb_)); x0 *= gb; fi = int(.02 * SR); x0[:fi] *= np.linspace(0, 1, fi)
        sf.write(os.path.join(work, 'v0.wav'), x0, SR, subtype='FLOAT'); c.ton = (cut - st0) * r
    subprocess.run(['rubberband', '-2', '-F', '-t', '%.5f' % r, '-p', str(shift), os.path.join(work, 'v0.wav'), os.path.join(work, 'v1.wav')], check=True, capture_output=True)   # R2, без --fine
    x = sf.read(os.path.join(work, 'v1.wav'))[0].astype(np.float32)
    # фаза сетки 1/16 по онсетам -> первый звук на такт
    y22 = librosa.resample(x, orig_sr=SR, target_sr=22050); oe = librosa.onset.onset_strength(y=y22, sr=22050, hop_length=128); t = np.arange(len(oe)) * 128 / 22050; best = (0, 0)
    for p in np.linspace(0, sx, 80, endpoint=False):
        g = np.arange(p, t[-1], sx); v = float(np.interp(g, t, oe).mean())
        if v > best[0]: best = (v, p)
    ph = best[1]; c.t0 = pre_bars * c.bar - ph
    if c.ton is not None:   # первое слово — ближайшая к такту 4 позиция на сетке 1/16 (фаза сетки сохраняется)
        m = round((pre_bars * c.bar - c.ton - c.t0) / sx); c.t0 += m * sx; c.first_word = c.t0 + c.ton
    nb = splice_bar + tail_bars; c.n = int(round(nb * c.bar * SR)); c.w0 = 0.; c.w1 = c.n / SR
    b, bsr = sf.read(os.path.join(beat_dir, 'beat.wav'), always_2d=True); assert bsr == SR; b = b.astype(np.float32)
    sp = int(round(splice_bar * c.bar * SR)); o0 = int(round(36 * c.bar * SR)); ol = int(round(tail_bars * c.bar * SR)); xf = int(.06 * SR)
    # сшивка хук -> аутро: равномощный кроссфейд 60 мс (аутро начинается на 60 мс раньше, чтобы доля легла на такт)
    head = b[:sp + xf].copy(); out = b[o0 - xf:o0 + ol].copy(); th = np.linspace(0, 1, xf)
    beat = np.zeros((sp + ol, 2), np.float32); beat[:sp] = head[:sp]
    beat[sp - xf:sp] = head[sp - xf:sp] * np.cos(th * np.pi / 2)[:, None] + b[o0 - xf:o0] * np.sin(th * np.pi / 2)[:, None]; beat[sp:sp + ol] = b[o0:o0 + ol]
    beat = beat[:c.n]; f = int(1.4 * SR); beat[-f:] *= np.linspace(1, 0, f)[:, None] ** 1.3
    c.beat = beat; v = np.zeros(c.n, np.float32); i0 = int(round(c.t0 * SR)); m = min(len(x), c.n - i0); v[i0:i0 + m] = x[:m]; c.vox = v
    c.vox_end = c.t0 + len(x) / SR; c.src_bpm = src_bpm; c.hk0 = pre_bars * c.bar + 8 * c.bar; c.hk1 = c.hk0 + 8 * c.bar
    c.sh = ('hook', c.hk0, c.hk1); c.sv = ('verse', pre_bars * c.bar, c.hk0)
    c.grid_phase_ms = round(ph * 1000); wr(os.path.join(work, 'beat_cut.wav'), beat); return c


def mixdown(c, vox, out, tag, vox_mid=4.0, dip=6.0, target=-9.5, cap=3.0, want=-3.0, vox_peak=None, glue=False):
    os.makedirs(out, exist_ok=True); W = lambda n: os.path.join(out, n); n = len(c.beat)
    vox = np.asarray(vox, np.float32); vox = vox[:n] if len(vox) >= n else np.pad(vox, ((0, n - len(vox)), (0, 0)))
    wr(W('beat.wav'), c.beat); wr(W('vox.wav'), vox)
    tg = target
    for _ in range(3):   # лимитер/потолок истинного пика съедают громкость: подправляем цель, пока LUFS не ляжет в ±.15
        vv, g = ext_track.finish_mix(W, c.bpm, n / SR, tg, want, vox_mid=vox_mid, log=lambda *a: None, chain=lambda i, o, bpm: shutil.copy(i, o), dip=dip, dip_stem=True, cap=cap, tp_max=-1.0, vox_peak=vox_peak, glue=glue)
        L = track.lufs(W('mix.mp3'))
        if abs(L - target) <= .15: break
        tg += target - L
    return dict(fader=round(vv, 1), gain=round(g, 1), lufs=round(track.lufs(W('mix.mp3')), 2), vox_peak_db=getattr(ext_track, 'LAST', {}).get('vox_peak'))


def clean(out, keep=('mix.mp3', 'vox_fx.mp3', 'beat.mp3', 'report.json')):
    for f in os.listdir(out):
        if f not in keep: os.remove(os.path.join(out, f))


# ---------- S1 hyper ----------
def autotune_world(W, k0, scale, strength=.9, glide_ms=18., fshift=1.09):
    pcs = np.array(sorted({(k0 + s) % 12 for s in scale})); f0 = W.f0.copy(); v = f0 > 0; m = np.zeros_like(f0); m[v] = 69 + 12 * np.log2(f0[v] / 440.)
    tgt = m.copy(); cand = np.arange(36, 100); cand = cand[np.isin(cand % 12, pcs)]
    tgt[v] = cand[np.abs(m[v][:, None] - cand[None, :]).argmin(1)]
    # сглаживание цели (глайд) только внутри озвученных участков
    k = max(1, int(round(glide_ms / W.fp))); out = m.copy(); idx = np.where(v)[0]
    if len(idx):
        segs = np.split(idx, np.where(np.diff(idx) > 1)[0] + 1)
        for s in segs:
            tt = tgt[s]; sm = np.convolve(np.pad(tt, (k, k), mode='edge'), np.ones(2 * k + 1) / (2 * k + 1), 'valid')[:len(tt)]
            out[s] = m[s] + strength * (sm - m[s])
    f = np.where(v, 440. * 2 ** ((out - 69) / 12), 0.); return f


def style_s1(c, work, log=print):
    x = c.vox; n = len(x); W = WorldStem(x, floor=80, ceil=1000); f_t = autotune_world(W, c.k0, c.scale, .9, 18.)
    pad = lambda y: np.pad(y, (0, max(0, n - len(y))))[:n]
    lead = pad(W.synth(f0=f_t, fshift=1.09)); dL = pad(W.synth(f0=f_t * 2 ** (.12 / 12), fshift=1.12)); dR = pad(W.synth(f0=f_t * 2 ** (-.12 / 12), fshift=1.06))
    hkm = np.zeros(n, np.float32); hkm[int(c.hk0 * SR):int(c.hk1 * SR + .8 * SR)] = 1; hkm = sosfilt(lp(25, 1), hkm).clip(0, 1)
    g = lambda d: 10 ** (d / 20); dv = .75 + .25 * hkm
    Lc = lead + dL * g(-5.5) * dv; Rc = lead + dR * g(-5.5) * dv; d_ = int(.008 * SR); Rc = np.concatenate([np.zeros(d_), Rc])[:n]
    y = np.stack([Lc, Rc], 1).astype(np.float32); y *= 10 ** ((rms_db(x[np.abs(x) > .01]) - rms_db(y[np.abs(y) > .01])) / 20)
    # децимация/биткраш только на верхах (>4.5 кГц) параллельно, насыщение
    hi = sosfilt(hp(4500), y, axis=0); hc = np.stack([crush(hi[:, i], 6, 3) for i in range(2)], 1); y = y + hc * g(-13)
    y = np.tanh(y * 1.5) / np.tanh(1.5) * .95
    # FX-куски по фразам
    ph = phrases(mono(y), gap=.1, thr_db=-30., minlen=.2); log('  фраз: %d  %s' % (len(ph), [(round(a + 0, 1), round(b, 1)) for a, b in ph]))
    # ревер-броски на концах фраз (хвост на 1.6 с, отдельно, ворота ПО ФРАЗЕ — без обрывов: плавный фейд)
    thr = np.zeros((n, 2), np.float32)
    for a, b in ph:
        s = int(max(0, b - .35) * SR); e = int(min(n / SR, b + .08) * SR); seg = y[s:e].copy() * np.hanning(2 * (e - s))[(e - s):][::-1][:, None] ** .3
        seg = seg * np.linspace(.4, 1, len(seg))[:, None]; w = reverb(mono(seg), rt=1.9, wet=1.0, damp=4800, seed=int(b * 3) % 91, ret_wet=True); m = min(len(w), n - s); thr[s:s + m] += w[:m] * .55
    # реверс-свелл перед первым хуком: последняя фраза до hk0 -> обратный ревер, кладём ПЕРЕД hk0
    prev = [p for p in ph if p[1] <= c.hk0 + .05]; sw_t = None; st_t = None
    if prev:
        a, b = prev[-1]; s = int(max(0, b - .6) * SR); e = int((b + .05) * SR); seg = mono(y[s:e]); w = reverb(seg[::-1].copy(), rt=1.7, wet=1.0, damp=5000, seed=3, ret_wet=True)[::-1]
        w = w * (np.linspace(0, 1, len(w))[:, None] ** 1.5) * .6; i = int(c.hk0 * SR) - len(w)
        if i > int(b * SR): thr[i:i + len(w)] += w; sw_t = round(i / SR, 2)
        if i <= int(b * SR) and len(w):   # фраза вплотную к хуку: свелл после её конца
            i = int((b + .02) * SR); w = w[len(w) // 2:]; thr[i:i + len(w)] += w[:n - i]; sw_t = round(i / SR, 2)
    # статтер на конце последней фразы хука (по 1/32, 5 повторов, без обнуления — повтор поверх хвоста)
    hk = [p for p in ph if c.hk0 + 1 < p[1] <= c.hk1 + .3]
    if hk:
        b = hk[len(hk) // 2][1]; yy = y.copy()
        for ch in (0, 1): yy[:, ch] = stutter(yy[:, ch], b + .02, c.bpm, reps=5, div=32, rise=1.07, decay=.82, gain=.9)
        y = yy; st_t = round(b, 2)
    log('  реверс-свелл %s, статтер %s' % (sw_t, st_t))
    ff_in = os.path.join(work, 'v_raw.wav'); wr(ff_in, y)
    ff(ff_in, os.path.join(work, 'v_p.wav'), 'highpass=f=150,acompressor=threshold=-27dB:ratio=3.5:attack=3:release=60:makeup=3,equalizer=f=3200:t=q:w=1:g=3,treble=g=5:f=9000,alimiter=limit=0.9:level=disabled')
    v = sf.read(os.path.join(work, 'v_p.wav'))[0].astype(np.float32); v = reverb(v, rt=.9, wet=.14, damp=7000, pre=.01, seed=4)
    snd = pingpong(mono(v), c.bpm, .1875, .4, 4200, 4, wet=.28 * 1.0)
    return (v + snd + thr).astype(np.float32), dict(phrases=len(ph), swell=sw_t, stutter=st_t)


# ---------- S2 chops + vocoder ----------
def make_grains(x, log=print):
    oen = librosa.onset.onset_detect(y=librosa.resample(x, orig_sr=SR, target_sr=22050), sr=22050, hop_length=128, units='time', backtrack=True, delta=.1); G = []
    for i, t in enumerate(oen):
        nxt = oen[i + 1] if i + 1 < len(oen) else t + .3; ln = float(np.clip(nxt - t, .08, .25)); s0 = int(max(0, t - .01) * SR); seg = x[s0:s0 + int(ln * SR)].copy()
        if len(seg) < int(.08 * SR) or rms_db(seg) < -40: continue
        try: W = WorldStem(seg, floor=80, ceil=1000)
        except Exception: continue
        v = W.f0 > 0
        if v.sum() < 7: continue
        en = np.log(W.sp.sum(1) + 1e-12); idx = np.where(v)[0]; mid = idx[len(idx) // 4: max(len(idx) // 4 + 1, 3 * len(idx) // 4)]; h = int(mid[np.argmax(en[mid])])
        G.append(dict(W=W, hold=h, t=float(t), stress=bool(en[h] > np.percentile(en[idx], 70)), dur=len(seg) / SR))
    log('  зёрен %d из %d онсетов' % (len(G), len(oen))); return G


def carrier(c, n):
    nbar = int(math.ceil(n / SR / c.bar)); hk0, hk1 = c.hk0, c.hk1
    chords = [chord_for_bar(c, b * c.bar, (b + 1) * c.bar) for b in range(nbar)]
    voices = [pw_const([(0., chords[0][vi])] + [(b * c.bar, chords[b][vi]) for b in range(1, nbar)], n) for vi in range(6)]
    ln = [(t, d, m, v) for t, d, m, v in c.ev['lead'] if hk0 <= t < hk1 + c.bar]; lk = [(0., fold(float(ln[0][2]), 57, 76))] + [(t, fold(float(m), 57, 76)) for t, d, m, v in ln]
    lead = pw_const(sorted(lk), n); gh = np.zeros(n); gh[int(hk0 * SR):int(min(hk1 + c.bar, n / SR) * SR)] = 1.; gh = sosfilt(lp(25, 1), gh).clip(0, 1); gch = 1 - .55 * gh; outs = []
    for sgn in (-1, 1):
        acc = np.zeros(n, np.float32)
        for vi, gv in ((0, 1.), (1, .85), (2, .85), (3, .6), (4, .5), (5, .4)):
            for dc in (-9, 0, 9): acc += saw_voice(voices[vi], dc + sgn * 3, ph0=.17 * vi) * (gv * .33 * gch).astype(np.float32)
        for dc in (-12, 0, 12): acc += saw_voice(lead, dc + sgn * 4, ph0=.3) * (.75 * gh).astype(np.float32) * .45
        acc += saw_voice(lead - 12, sgn * 5, ph0=.6) * (.55 * gh).astype(np.float32); outs.append(acc)
    return outs


def style_s2(c, work, log=print):
    x = c.vox; n = len(x); st = c.bar / 16; G = make_grains(x, log); rs = np.random.RandomState(11)
    pool = sorted(range(len(G)), key=lambda i: -(G[i]['dur'] + (.1 if G[i]['stress'] else 0)))[:min(24, len(G))]; cache = {}
    def render(gi, midi, dur, fs, kind='pluck'):
        k = (gi, int(round(midi)), round(dur, 2), round(fs, 2), kind)
        if k not in cache: cache[k] = chop(G[gi], midi, dur, fs, kind=kind)
        return cache[k]
    L = np.zeros(n, np.float32); Rr = np.zeros(n, np.float32); hk0, hk1, vs0 = c.hk0, c.hk1, c.sv[1]; ntr = 0
    def put(y, t, pan, gain):
        i = int(round(t * SR)); m = min(len(y), n - i)
        if m > 0: L[i:i + m] += y[:m] * gain * (1 - max(0, pan)); Rr[i:i + m] += y[:m] * gain * (1 + min(0, pan))
    lead = [(t, d, m, v) for t, d, m, v in c.ev['lead'] if vs0 - .05 <= t < hk1 + .2]; bass = [(t, d, m, v) for t, d, m, v in c.ev['b808'] if vs0 <= t < hk1 + .3]
    bt = np.array([b[0] for b in bass]); ln = np.array([l[0] for l in lead])
    for t, d, m, v in lead:
        inh = hk0 - .02 <= t < hk1
        if not inh and d < .19: continue
        if inh and d < .09: continue
        midi = fold(float(m), 59, 77); slot = int(round((t - hk0) / st)); gi = pool[(slot // 2 + (3 if inh else 0)) % len(pool)] if slot % 2 == 0 else pool[(slot * 5 + 1) % len(pool)]
        dur = max(.1, min(d * .95, .5)) if inh else min(d, .35); y = render(gi, midi, dur, 1.1 if inh else 1.0)
        if inh and dur >= .28: y = gate16(y, c.bpm, t, (1, 0, 1, 1) if (slot // 16) % 2 == 0 else (1, 1, 0, 1))
        put(y, t, ((-1) ** (slot // 2)) * .35, 1.0 if inh else .6); ntr += 1
    for t, d, m, v in bass:
        if d < .19 or (len(ln) and np.min(np.abs(ln - t)) < .07): continue
        inh = t >= hk0 - .02; slot = int(round(t / st)); gi = pool[(slot // 3) % min(10, len(pool))]; put(render(gi, float(m) + 24, min(d * 1.1, .45), 1.0), t, 0., .8 if inh else .55); ntr += 1
    log('  чопов %d' % ntr)
    chp = np.stack([L, Rr], 1)
    # вокодер-дубль: модулятор = вокал, несущая = пилы по корням 808 / лид в хуке
    cl, cr = carrier(c, n); nz = rs.randn(n).astype(np.float32); VL, VR = vocoder(x, cl, cr, nz); voc = np.stack([VL, VR], 1)
    voc *= 10 ** ((rms_db(x[np.abs(x) > .01]) - rms_db(voc[np.abs(voc) > .01])) / 20)
    ref = rms_db(x[np.abs(x) > .01]); chp *= 10 ** ((ref - 4 - rms_db(chp[np.abs(chp) > .005])) / 20)
    main = stereo(x) * 10 ** (-2 / 20); y = main + voc * 10 ** (-8 / 20) + chp * 1.0
    # лёгкая обработка суммы
    wr(os.path.join(work, 'v_raw.wav'), y)
    ff(os.path.join(work, 'v_raw.wav'), os.path.join(work, 'v_p.wav'), 'highpass=f=140,acompressor=threshold=-25dB:ratio=3:attack=4:release=70:makeup=3,equalizer=f=3000:t=q:w=1:g=2.5,treble=g=3:f=8000,alimiter=limit=0.9:level=disabled')
    v = sf.read(os.path.join(work, 'v_p.wav'))[0].astype(np.float32); v = reverb(v, rt=1.2, wet=.16, damp=6000, pre=.015, seed=6)
    return (v + pingpong(mono(v), c.bpm, .1875, .4, 3500, 4, wet=.2)).astype(np.float32), dict(chops=ntr, grains=len(G))


# ---------- S3 lofi ----------
def style_s3(c, work, log=print):
    x = c.vox; n = len(x); rs = np.random.RandomState(9)
    t1 = sosfilt(hp(250), sosfilt(lp(5000, 4), x)); t1 = crush(t1, 10, 4); t1 = sosfilt(lp(5200, 2), t1); t1 = wobble(t1, depth_ms=1.8, f=.5, flut_ms=.4, ff_=6.3, seed=1.0)
    t1 = np.tanh(t1 * 1.7) / np.tanh(1.7) * .9
    y = stereo(t1)
    hiss = (sosfilt(hp(2500), rs.randn(n)) * 10 ** (-50 / 20)).astype(np.float32); crk = np.zeros(n, np.float32); pos = rs.choice(n, int(n / SR * 6), replace=False); crk[pos] = rs.randn(len(pos)) * .045
    crk = sosfilt(bp(800, 7000), crk).astype(np.float32); hum = (np.sin(2 * np.pi * 60 * np.arange(n) / SR) * 10 ** (-62 / 20)).astype(np.float32)
    y = y + stereo(hiss + crk + hum)
    wr(os.path.join(work, 'v_raw.wav'), y)
    ff(os.path.join(work, 'v_raw.wav'), os.path.join(work, 'v_p.wav'), 'highpass=f=240,lowpass=f=5200,acompressor=threshold=-28dB:ratio=2.8:attack=8:release=140:makeup=4,equalizer=f=1200:t=q:w=1:g=1.5,asoftclip=type=tanh:param=1.15,alimiter=limit=0.9:level=disabled')
    v = sf.read(os.path.join(work, 'v_p.wav'))[0].astype(np.float32)
    d = pingpong(mono(v), c.bpm, .1875, .5, 2400, 5, wet=.38); v2 = reverb(v, rt=1.1, wet=.5, damp=3000, pre=.02, seed=8)
    return (v2 + d).astype(np.float32), dict()


# ---------- S1b: взрослый голос, без «мокрых» звуков ----------
def deess(x, lo=4500., hi=10000., thr=.45, rel_ms=30.):
    """динамический де-эссер: полоса lo..hi прижимается, если её огибающая > thr * огибающей 1–4 кГц"""
    bh = sosfilt(bp(lo, hi, 2), x); bm = sosfilt(bp(1000, 4000, 2), x); H = int(.003 * SR)
    sm = lambda a: np.sqrt(np.maximum(sosfilt(lp(120, 1), a ** 2), 0))
    eh, em = sm(bh), sm(bm); g = np.minimum(1., thr * (em + 2e-4) / (eh + 1e-9)); g = np.minimum.accumulate(g[::-1])[::-1] if False else g; g = sosfilt(lp(60, 1), g).clip(.1, 1)
    return (x - bh + bh * g).astype(np.float32)


def declick(x, k=6., ms=3.):
    """губные клики: 1-мс пики в 3–10 кГц, выше k * локальная медиана (50 мс), -> гейн по окну ±ms (плавно)"""
    from scipy.ndimage import median_filter, maximum_filter1d
    hi = sosfilt(bp(3000, 10000, 2), x); h1 = int(.001 * SR); k1 = len(hi) // h1; e = np.sqrt((hi[:k1 * h1].reshape(k1, h1) ** 2).mean(1)); med = median_filter(e, size=51) + 3e-5
    pk = (e > k * med) & (e > 10 ** (-52 / 20)); w = maximum_filter1d(pk.astype(np.float32), size=int(2 * ms) + 1)
    g = 1 - .85 * np.repeat(w, h1); g = np.pad(g, (0, len(x) - len(g)), constant_values=1.); g = sosfilt(lp(500, 1), g).clip(.1, 1); return (x * g).astype(np.float32), int(pk.sum())


DBG = {}


def style_s1b(c, work, log=print, cmode=False):
    x0 = c.vox; n = len(x0); x, nclk = declick(x0); x = deess(x); log('  де-клик %d, де-эсс до WORLD' % nclk)
    W = WorldStem(x, floor=80, ceil=1000); f_t = autotune_world(W, c.k0, c.scale, .7, 27.)
    pad = lambda y: np.pad(y, (0, max(0, n - len(y))))[:n]
    lead = pad(W.synth(f0=f_t, fshift=.97)); dL = pad(W.synth(f0=f_t * 2 ** (.12 / 12), fshift=1.0)); dR = pad(W.synth(f0=f_t * 2 ** (-.12 / 12), fshift=.95))
    # маска озвончённых кадров (WORLD-озвончённость, края ~15 мс); безголосое/дыхание — сухим (после де-эссера), тише
    vm = np.repeat((W.f0 > 0).astype(np.float32), int(W.fp * SR / 1000) + 1)[:n]; vm = np.pad(vm, (0, n - len(vm))); mvo = sosfilt(lp(40, 1), vm).clip(0, 1)
    ph0 = phrases(x, gap=.1, thr_db=-30., minlen=.2); dg = np.full(n, .5, np.float32)
    if ph0: a0 = ph0[0][0]; dg[int(max(0, a0 - .8) * SR):int(a0 * SR)] = .18   # перед первой фразой: вдох/клики −15 дБ
    dry = pad(x) * (1 - mvo) * dg
    hkm = np.zeros(n, np.float32); hkm[int(c.hk0 * SR):int(c.hk1 * SR + .8 * SR)] = 1; hkm = sosfilt(lp(25, 1), hkm).clip(0, 1)
    g = lambda d: 10 ** (d / 20); dv = .75 + .25 * hkm
    Lc = (lead + dL * g(-5.5) * dv) * mvo + dry; Rc = (lead + dR * g(-5.5) * dv) * mvo + dry; d_ = int(.008 * SR); Rc = np.concatenate([np.zeros(d_), Rc])[:n]
    y = np.stack([Lc, Rc], 1).astype(np.float32); y *= 10 ** ((rms_db(x[np.abs(x) > .01]) - rms_db(y[np.abs(y) > .01])) / 20)
    DBG['world'] = y.copy(); y = np.stack([deess(y[:, 0]), deess(y[:, 1])], 1)   # де-эссер ДО краша/насыщения
    hi = sosfilt(hp(4500), y, axis=0); hc = np.stack([crush(hi[:, i], 8, 2) for i in range(2)], 1) * mvo[:, None]; y = y + hc * g(-15)
    DBG['deess'] = y.copy(); y = np.tanh(y * 1.3) / np.tanh(1.3) * .95; DBG['crush'] = y.copy()
    ph = phrases(mono(y), gap=.1, thr_db=-30., minlen=.2); log('  фраз: %d' % len(ph))
    thr = np.zeros((n, 2), np.float32)
    for ip, (a, b) in enumerate(ph):
        if cmode and ip == 0: continue   # первую фразу не бросаем в ревер/дилей
        s = int(max(0, b - .35) * SR); e = int(min(n / SR, b + .08) * SR); seg = y[s:e].copy() * np.hanning(2 * (e - s))[(e - s):][::-1][:, None] ** .3
        if cmode: seg = np.stack([sosfilt(lp(3500, 2), seg[:, 0]), sosfilt(lp(3500, 2), seg[:, 1])], 1) * mvo[s:e, None]   # без шипящих
        seg = seg * np.linspace(.4, 1, len(seg))[:, None]; w = reverb(mono(seg), rt=1.9, wet=1.0, damp=4800, seed=int(b * 3) % 91, ret_wet=True); m = min(len(w), n - s); thr[s:s + m] += w[:m] * .55
    prev = [p for p in ph if p[1] <= c.hk0 + .05]; sw_t = None; st_t = None
    if prev:
        a, b = prev[-1]; s = int(max(0, b - .6) * SR); e = int((b + .05) * SR); seg = mono(y[s:e]); w = reverb(seg[::-1].copy(), rt=1.7, wet=1.0, damp=5000, seed=3, ret_wet=True)[::-1]
        w = w * (np.linspace(0, 1, len(w))[:, None] ** 1.5) * .6; i = int(c.hk0 * SR) - len(w)
        if i > int(b * SR): thr[i:i + len(w)] += w; sw_t = round(i / SR, 2)
        if i <= int(b * SR) and len(w):
            i = int((b + .02) * SR); w = w[len(w) // 2:]; thr[i:i + len(w)] += w[:n - i]; sw_t = round(i / SR, 2)
    hk = [p for p in ph if c.hk0 + 1 < p[1] <= c.hk1 + .3]
    if hk:
        b = hk[len(hk) // 2][1]; yy = y.copy()
        for ch in (0, 1): yy[:, ch] = stutter(yy[:, ch], b + .02, c.bpm, reps=5, div=32, rise=1.07, decay=.82, gain=.9)
        y = yy; st_t = round(b, 2)
    ff_in = os.path.join(work, 'v_raw.wav'); wr(ff_in, y)
    ff(ff_in, os.path.join(work, 'v_p.wav'), 'highpass=f=150,acompressor=threshold=-27dB:ratio=3.5:attack=3:release=60:makeup=3,equalizer=f=3200:t=q:w=1:g=2,treble=g=1.5:f=9000,alimiter=limit=0.9:level=disabled')
    v = sf.read(os.path.join(work, 'v_p.wav'))[0].astype(np.float32)
    if cmode:   # одна общая «комната» с битом; хвост голосового ревера придавлен кликом; дилей — без шипящих и без первой фразы
        wv = room(v) * .14 * kick_duck(c, len(v))[:, None]; v = v + wv
        pin = sosfilt(lp(3500, 2), mono(v)) * mvo; t1 = (ph[0][1] + .05) if ph else 0; pin[:int(t1 * SR)] = 0; pin *= np.minimum(1, np.arange(n) / (.01 * SR))
        snd = pingpong(pin, c.bpm, .1875, .4, 3500, 4, wet=.26)
    else:
        v = reverb(v, rt=.9, wet=.14, damp=7000, pre=.01, seed=4); snd = pingpong(mono(v), c.bpm, .1875, .4, 4200, 4, wet=.28)
    DBG['chain'] = v.copy(); DBG['pp'] = snd.copy(); DBG['thr'] = thr.copy()
    return (v + snd + thr).astype(np.float32), dict(phrases=len(ph), swell=sw_t, stutter=st_t, declick=nclk)



def room(x, rt=1.0, damp=6500):
    """общая комната: ТОЛЬКО влажный сигнал; одна и та же импульсная характеристика (seed) для бита и голоса"""
    return reverb(x, rt=rt, wet=1.0, damp=damp, pre=.008, seed=21, ret_wet=True)


def kick_duck(c, n, depth=.55, tau=.14):
    """сайдчейн кика на хвосты голосового ревера: 1 - depth*exp(-(t-kick)/tau) после каждого кика"""
    t = np.arange(n) / SR; g = np.ones(n, np.float32)
    for k in c.ev['kick']:
        i = int(k[0] * SR)
        if i >= n: continue
        m = min(n - i, int(.6 * SR)); g[i:i + m] = np.minimum(g[i:i + m], 1 - depth * (1 - np.exp(-np.arange(m) / (.004 * SR))) * 0 - depth * np.exp(-np.arange(m) / (tau * SR)))
    return sosfilt(lp(300, 1), g).clip(0, 1).astype(np.float32)


def hit_times(c):
    import rapfit as R
    g = R.Grid(c.ev); return np.array(sorted(list(g.ktime.values()) + list(g.stime.values())))


def fit_rhythm(c, work, shift, max_word=.15, max_phrase=.10, log=print, pct=75.):
    """слоговая подгонка: ядра слогов (гласные) -> ударные на кик/снейр; DP по сдвигам 5 мс, растяжка интервала между соседними ядрами в пределах ±max_word (через паузу ±45 %),
    за фразу ±max_phrase (штраф растёт, пока не уложится); rubberband R2 --timemap (без --fine) от исходника, с -F и сдвигом тональности. Обновляет c.vox, c.t0"""
    import rapfit as R
    x0, _ = sf.read(os.path.join(work, 'v0.wav')); x0 = x0.astype(np.float32); r = c.src_bpm / c.bpm
    N0, _e = R.find_nuclei(x0, SR, 40); N = []
    for q in N0:   # слитые ядра (< 100 мс) — оставляем более выраженное
        if N and q['v'] - N[-1]['v'] < .10:
            if q['prom'] > N[-1]['prom']: N[-1] = q
        else: N.append(q)
    PO = .035   # P-center: якорь = пик гласной − 35 мс (пик сам звучит «позади» доли)
    tv = np.array([q['p'] - PO for q in N]) * r; prom = np.array([q['prom'] for q in N])
    stress = prom >= np.percentile(prom, pct); n = len(N); hits = hit_times(c); base = c.t0
    sidx = np.where(stress)[0]; m_ = len(sidx); ts = tv[sidx]
    gap = np.array([N[sidx[i + 1]]['a'] - N[sidx[i]]['e'] for i in range(m_ - 1)]) * r; brk = gap > .3
    S = np.arange(-.30, .3001, .005); ns = len(S)
    def node(i):
        d = np.abs((base + ts[i] + S)[:, None] - hits[None]).min(1); c0 = np.where(d < .012, 0., 4. + 40 * d) + .15 * (S / .08) ** 2
        return c0 + (1e9 * (np.abs(S) > .06) if i == 0 else 0)   # первое слово остаётся у такта (±60 мс)
    for lam in (40., 150., 600.):
        cost = node(0); bp_ = []
        for i in range(1, m_):
            dt = max(ts[i] - ts[i - 1], .02); lim = .45 if brk[i - 1] else max_word; ds = S[None, :] - S[:, None]; ratio = (dt + ds) / dt
            tr = np.where(np.abs(ratio - 1) <= lim, lam * (ratio - 1) ** 2, 1e9); tot = cost[:, None] + tr; j = tot.argmin(0); bp_.append(j); cost = tot[j, np.arange(ns)] + node(i)
        k = int(cost.argmin()); idx = [k]
        for j in reversed(bp_): k = int(j[k]); idx.append(k)
        shs = S[idx[::-1]]; ph_id = np.concatenate([[0], np.cumsum(brk)]); worst = 0.
        for p_ in set(ph_id):
            mm = np.where(ph_id == p_)[0]
            if len(mm) > 2 and ts[mm[-1]] - ts[mm[0]] > .5: worst = max(worst, abs((ts[mm[-1]] + shs[mm[-1]] - ts[mm[0]] - shs[mm[0]]) / (ts[mm[-1]] - ts[mm[0]]) - 1))
        if worst <= max_phrase: break
    sh = np.interp(tv, ts, shs)   # у остальных ядер сдвиг линейно между ударными (растяжка внутри интервала равномерна)
    s0 = shs[0]; dst = tv + sh - s0; dur = len(x0) / SR; dend = dur * r + sh[-1] - s0
    # якоря по началу гласной (v) — монотонны по построению; пик берём лишь как контрольную точку для метрик
    K = [(0., 0.)] + [(q['p'] - PO, d_) for q, d_ in zip(N, dst)] + [(dur, dend)]
    K = [K[0]] + [k for i, k in enumerate(K[1:], 1) if k[0] > K[i - 1][0] + 1e-4 and k[1] > K[i - 1][1] + 1e-4]
    mp = os.path.join(work, 'tmap.txt'); open(mp, 'w').write(''.join('%d %d\n' % (int(round(a * SR)), int(round(b * SR))) for a, b in K))
    subprocess.run(['rubberband', '-q', '-2', '-F', '-p', str(shift), '--timemap', mp, '-D', '%.5f' % dend, os.path.join(work, 'v0.wav'), os.path.join(work, 'v2.wav')], check=True, capture_output=True)
    def place(y, t0):
        z = np.zeros(c.n, np.float32); i0 = int(round(t0 * SR)); m = min(len(y), c.n - i0); z[i0:i0 + m] = y[:m]; return z
    subprocess.run(['rubberband', '-q', '-2', '-F', '--timemap', mp, '-D', '%.5f' % dend, os.path.join(work, 'v0.wav'), os.path.join(work, 'v2np.wav')], check=True, capture_output=True)
    subprocess.run(['rubberband', '-q', '-2', '-F', '-t', '%.5f' % r, os.path.join(work, 'v0.wav'), os.path.join(work, 'v1np.wav')], check=True, capture_output=True)
    def realized(path, t0, exp):
        y = sf.read(path)[0].astype(np.float32); N2, _ = R.find_nuclei(y / (np.abs(y).max() + 1e-9) * .9, SR, 40); t2 = np.array([q['p'] - PO for q in N2]) + t0
        near = np.array([t2[np.abs(t2 - e).argmin()] for e in exp]); ok = np.abs(near - exp) < .05; d = np.abs(near[:, None] - hits[None]).min(1)
        return dict(found=round(float(ok.mean()), 2), on25=round(float((d[ok] < .025).mean()), 3), on40=round(float((d[ok] < .04).mean()), 3), n=int(len(exp)))
    real_after = realized(os.path.join(work, 'v2np.wav'), base + s0, base + ts + shs - s0 + 0 * s0); real_before = realized(os.path.join(work, 'v1np.wav'), base, base + ts)
    for f_ in ('v2np.wav', 'v1np.wav'): os.remove(os.path.join(work, f_))
    y = sf.read(os.path.join(work, 'v2.wav'))[0].astype(np.float32); c.vox = np.zeros(c.n, np.float32); c.t0 = base + s0; i0 = int(round(c.t0 * SR)); m = min(len(y), c.n - i0); c.vox[i0:i0 + m] = y[:m]
    ratios = np.array([(ts[i] + shs[i] - ts[i - 1] - shs[i - 1]) / max(ts[i] - ts[i - 1], 1e-3) for i in range(1, m_) if not brk[i - 1]]); dev = np.abs(ratios - 1)
    before = hit_metric(hits, base + tv, stress); after = hit_metric(hits, base + tv + sh, stress)
    rep = dict(realized_before=real_before, realized_after=real_after, syl=int(n), stressed=int(stress.sum()), planned_before=before, planned_after=after, word_stretch_max=round(float(dev.max()), 3), word_stretch_mean=round(float(dev.mean()), 3), phrase_stretch_max=round(float(worst), 3), shift0_ms=round(s0 * 1000))
    log('  ритм: %s' % rep); return rep


def hit_metric(hits, t, stress, tol=.025):
    d = np.abs(t[:, None] - hits[None]).min(1); return round(float((d[stress] < tol).mean()), 3)


def measure_stem(c, x, pct=75.):
    """НЕЗАВИСИМО: ядра слогов заново по готовому стему (мимо плана), ударные = prominence >= медианы; доля в ±25 мс от кика/снейра и ±40 мс"""
    import rapfit as R
    x = np.asarray(mono(x), np.float32); N, _ = R.find_nuclei(x / (np.abs(x).max() + 1e-9) * .9, SR, 40); t = np.array([q['v'] for q in N]); pr = np.array([q['prom'] for q in N]); st = pr >= np.median(pr); h = hit_times(c)
    d = np.abs(t[:, None] - h[None]).min(1); return dict(n=len(t), stressed=int(st.sum()), on25=round(float((d[st] < .025).mean()), 3), on40=round(float((d[st] < .04).mean()), 3), all25=round(float((d < .025).mean()), 3))


def glue(path_in, path_out, ratio=1.5, thr_db=-20., sat=1.12):
    """общая шина склейки: мягкий компрессор (кадры 5 мс, атака 20 / релиз 150 мс) + лёгкое насыщение; возвращает GR (средний, p95 по громким кадрам)"""
    x, sr = sf.read(path_in, always_2d=True); x = x.astype(np.float32); H = int(.005 * sr); k = len(x) // H
    lvl = 10 * np.log10(np.maximum((x[:k * H].reshape(k, H, 2) ** 2).mean((1, 2)), 1e-12)); over = np.maximum(lvl - thr_db, 0); gr = over * (1 - 1 / ratio)
    a = 1 - np.exp(-1 / (20 / 5)); rl = 1 - np.exp(-1 / (150 / 5)); sm = np.zeros(k); v = 0.
    for i in range(k): v += (a if gr[i] > v else rl) * (gr[i] - v); sm[i] = v
    gi = np.interp(np.arange(len(x)), (np.arange(k) + .5) * H, sm); y = x * (10 ** (-gi / 20))[:, None]; y = np.tanh(y * sat) / np.tanh(sat) if sat > 1 else y
    sf.write(path_out, y.astype(np.float32), sr, subtype='PCM_24'); act = sm[lvl > lvl.max() - 15]; return dict(gr_mean=round(float(act.mean()), 2), gr_p95=round(float(np.percentile(act, 95)), 2))


def stop_gate(x, t_end, length=.22, floor_db=-23., fo=.014, fi=.008):
    """короткий стоп перед хуком: падение до floor за fo, держим, возврат за fi к t_end (косинусные края, без нуля)"""
    g = np.ones(len(x), np.float32); a = int((t_end - length) * SR); b = int(t_end * SR); fl = 10 ** (floor_db / 20); o = int(fo * SR); ii = int(fi * SR)
    g[a:b] = fl; g[a - o:a] = fl + (1 - fl) * .5 * (1 + np.cos(np.linspace(0, np.pi, o))); g[b:b + ii] = fl + (1 - fl) * .5 * (1 - np.cos(np.linspace(0, np.pi, ii)))
    return x * (g[:, None] if x.ndim == 2 else g)


def pause_boost(beat, voice_dry, db=1.5, min_gap=.25, ramp=.08):
    """в паузах голоса (> min_gap) бит громче на db (808/лид «подыгрывают»), плавные края"""
    H = int(.02 * SR); k = len(voice_dry) // H; e = 20 * np.log10(np.sqrt((voice_dry[:k * H].reshape(k, H) ** 2).mean(1)) + 1e-9); sil = e < (e.max() - 45); g = np.zeros(len(beat), np.float32); i = 0
    while i < k:
        if sil[i]:
            j = i
            while j < k and sil[j]: j += 1
            if (j - i) * .02 >= min_gap: g[i * H:j * H] = 1
            i = j
        else: i += 1
    g = sosfilt(lp(1 / ramp * 2, 1), g).clip(0, 1); return beat * (10 ** (db * g / 20))[:, None], float(g.mean())


def style_s1c(c, work, log=print): return style_s1b(c, work, log, cmode=True)
def run_s1c(c, work, out, shift, target=-9.5, log=print):


    W = lambda n: os.path.join(out, n); rep = {}
    rep['fit'] = fit_rhythm(c, work, shift, log=log)
    # бит: общая комната (8–10 %), подыгрывание в паузах голоса, стоп перед хуком — вместе с голосом
    dry = c.vox.copy(); beat = c.beat; beat = beat + room(beat) * .09; beat, pf = pause_boost(beat, dry, 1.5); rep['pause_frac'] = round(pf, 2)
    c.beat = beat; v, inf = style_s1c(c, work, log); v = stop_gate(v, c.hk0); c.beat = stop_gate(c.beat, c.hk0); rep.update(inf)
    os.makedirs(out, exist_ok=True); n = len(c.beat); v = v[:n] if len(v) >= n else np.pad(v, ((0, n - len(v)), (0, 0))); wr(W('beat.wav'), c.beat); wr(W('vox.wav'), v)
    tg = target
    for _ in range(4):
        vv, g = ext_track.finish_mix(W, c.bpm, n / SR, tg, -3.0, vox_mid=4.7, log=lambda *a: None, chain=lambda i, o, bpm: shutil.copy(i, o), dip=4.5, dip_stem=True, cap=3.0, tp_max=-1.0)
        rep['glue'] = glue(W('mix.wav'), W('mix_g.wav'), 1.5, -13., 1.12); ceil = .89
        while True:
            g2 = ext_track.master(W('mix_g.wav'), W('mix.mp3'), tg, n / SR, c.bpm, ceil)
            if ext_track.true_peak(W('mix.mp3')) <= -1.0 or ceil <= .7: break
            ceil -= .03
        L = track.lufs(W('mix.mp3'))
        if abs(L - target) <= .15: break
        tg += target - L
    rep.update(lufs=round(L, 2), tp=round(ext_track.true_peak(W('mix.mp3')), 2), fader=round(vv, 1)); return rep


STY = dict(S1c=(style_s1c, 'S1c_hyper', 4.7, 6.0), S1b=(style_s1b, 'S1b_hyper', 4.7, 6.0), S1=(style_s1, 'S1_hyper', 4.0, 6.0), S2=(style_s2, 'S2_chops', 4.0, 6.0), S3=(style_s3, 'S3_lofi', 4.0, 4.0))

if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('vocals'); ap.add_argument('beat'); ap.add_argument('out'); ap.add_argument('--src-bpm', type=float, default=145.); ap.add_argument('--shift', type=int, default=2); ap.add_argument('--only', default='S1,S2,S3'); ap.add_argument('--target', type=float, default=-9.5); ap.add_argument('--cut', type=float, default=None); ap.add_argument('--splice', type=int, default=20)
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True); work = os.path.join(a.out, '_w'); os.makedirs(work, exist_ok=True)
    c = prep(a.vocals, a.beat, work, a.src_bpm, a.shift, splice_bar=a.splice, cut=a.cut); print('vox start %.3f s, end %.2f s, grid phase %d мс, k0 %s %s, beat %.1f s' % (c.t0, c.vox_end, c.grid_phase_ms, c.k0, c.mname, len(c.beat) / SR))
    for s in a.only.split(','):
        fn, name, vm, dip = STY[s]; d = os.path.join(a.out, name); os.makedirs(d, exist_ok=True)
        if s == 'S1c':
            rep = run_s1c(c, work, d, a.shift, a.target); json.dump(rep, open(os.path.join(d, 'report.json'), 'w'), indent=1); print(json.dumps(rep)); shutil.copy(os.path.join(d, 'mix.mp3'), os.path.join(a.out, name + '.mp3')); clean(d); continue
        v, inf = fn(c, d, print); rep = mixdown(c, v, d, s, vm, dip, a.target); rep.update(inf); rep['style'] = name; json.dump(rep, open(os.path.join(d, 'report.json'), 'w'), indent=1); print(json.dumps(rep))
        shutil.copy(os.path.join(d, 'mix.mp3'), os.path.join(a.out, name + '.mp3')); clean(d)
    shutil.rmtree(work, ignore_errors=True)
