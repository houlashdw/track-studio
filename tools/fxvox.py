"""Голос TTS (строки) под бит из приложения + жирные эффекты + сведение/мастер под этот бит.
python3 tools/fxvox.py --lines /tmp/tts5 --prefix silero_baya --beat /tmp/vb --out /tmp/fx/baya
Строки: <prefix>_<i>.flac, 0–7 куплеты (4+4), 8–11 хук. Бит: local_beat.py (beat.wav, beat_info.json, beat_events.json).
Эффекты: хард-тюн в лад бита (WORLD), сатурация, стерео-дабл, октавы и фейзер на хуке, телефон+краш на куплете 2,
тейп-стоп перед хуком, статтер концов хука, реверс-свелл перед хуком, дилей-броски концов строк, плейт-ревер.
Сведение: revoice.mix (finish_mix: уровень голоса по 1–4 кГц, провал бита под голосом, мастер −10 LUFS, TP ≤ −1)."""
import sys, os, json, argparse, subprocess, tempfile
import numpy as np, soundfile as sf, librosa, pyworld as pw
from pedalboard import (Pedalboard, HighpassFilter, LowpassFilter, Compressor, Distortion, PeakFilter, HighShelfFilter,
                        Reverb, Delay, Phaser, Chorus, Bitcrush, Gain)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import revoice as R
SR = 44100


def load_line(p):
    y, _ = librosa.load(p, sr=SR, mono=True)
    e = librosa.feature.rms(y=y, frame_length=1024, hop_length=256)[0]; db = 20 * np.log10(e + 1e-9); on = np.where(db > db.max() - 35)[0]
    y = y[max(0, on[0] * 256 - 300):min(len(y), (on[-1] + 2) * 256 + 1500)]
    return (y / (np.abs(y).max() + 1e-9) * .8).astype(np.float32)


def scale_pcs(ev):
    h = np.zeros(12)
    for k in ('lead', 'b808', 'arp', 'stab'):
        for e in ev.get(k, []): h[int(round(e[2])) % 12] += max(e[1], .05)
    h /= h.sum() + 1e-9; return [i for i in range(12) if h[i] >= .03]


def hardtune(y, pcs, strength=1.0, shift=0.0):
    x = y.astype(np.float64); f0, t = pw.harvest(x, SR, f0_floor=70, f0_ceil=800, frame_period=5); sp = pw.cheaptrick(x, f0, t, SR); ap = pw.d4c(x, f0, t, SR)
    v = f0 > 0; m = np.where(v, 69 + 12 * np.log2(np.maximum(f0, 1) / 440), 0) + shift
    cand = np.array([p + 12 * o for o in range(2, 9) for p in pcs], float); tgt = m.copy()
    for i in np.where(v)[0]: tgt[i] = cand[np.argmin(np.abs(cand - m[i]))]
    k = np.ones(3) / 3; tgt_s = np.where(v, np.convolve(tgt, k, 'same'), 0)   # быстрая подстройка (≈15 мс) — слышно «хард-тюн»
    out = m + strength * (tgt_s - m); f = np.where(v, 440 * 2 ** ((out - 69) / 12), 0)
    return pw.synthesize(f, sp, ap, SR, 5).astype(np.float32)[:len(y)]


def stretch(y, r):
    if abs(r - 1) < .02: return y
    d = tempfile.mkdtemp(); i, o = d + '/i.wav', d + '/o.wav'; sf.write(i, y, SR, subtype='FLOAT')
    subprocess.run(['rubberband', '-q', '-3', '-F', '-T', '%.4f' % (1 / r), i, o], check=True, capture_output=True); w, _ = sf.read(o); return w.astype(np.float32)


def gwarp(y, t0, step, hit, q=.9):
    """атаки слогов строки (начало строки = t0 в треке) -> к ближайшей 1/16 (кик/снейр/доля притягивают), rubberband --timemap"""
    on = librosa.onset.onset_detect(y=librosa.resample(y, orig_sr=SR, target_sr=22050), sr=22050, units='time', hop_length=128)
    K = [(0., 0.)]
    for t in on:
        s = (t0 + t) / step; base = int(round(s)); best = min((abs(c - s) - .35 * hit.get(c, 0.), c) for c in (base - 1, base, base + 1))
        nt = t + q * (best[1] * step - t0 - t)
        if nt - K[-1][1] < .05 or t - K[-1][0] < .05: continue
        K.append((t, nt))
    end = len(y) / SR; K.append((end, end + K[-1][1] - K[-1][0])); out = [(0., max(0., K[1][1] if len(K) > 2 and K[1][0] < .02 else 0.))]
    for i, o in K[1:]:
        pi, po = out[-1]; di = i - pi
        if di <= 0: continue
        out.append((i, float(np.clip(o, po + .6 * di, po + 1.7 * di))))
    d = tempfile.mkdtemp(); fi, mp, fo = d + '/i.wav', d + '/m.txt', d + '/o.wav'; sf.write(fi, y, SR, subtype='FLOAT')
    open(mp, 'w').write('\n'.join('%d %d' % (int(round(i * SR)), int(round(o * SR))) for i, o in out))
    r = subprocess.run(['rubberband', '-q', '--timemap', mp, '-D', '%.5f' % out[-1][1], fi, fo], capture_output=True)
    if r.returncode: return y
    w, _ = sf.read(fo); return w.astype(np.float32)


def P(*fx): return Pedalboard(list(fx))


def main():
    a = argparse.ArgumentParser(); a.add_argument('--lines', required=True); a.add_argument('--prefix', required=True); a.add_argument('--beat', required=True)
    a.add_argument('--out', required=True); a.add_argument('--tune', type=float, default=1.0); a.add_argument('--shift', type=float, default=0); a.add_argument('--lufs', type=float, default=-10.)
    A = a.parse_args(); os.makedirs(A.out, exist_ok=True)
    info = json.load(open(A.beat + '/beat_info.json')); ev = json.load(open(A.beat + '/beat_events.json')); bpm = float(info['bpm']); bar = 240 / bpm; s16 = bar / 16
    hit = {}
    for k, w in (('kick', 2.), ('snare', 2.)):
        for e in ev.get(k, []): c = int(round(e[0] / s16)); hit[c] = max(hit.get(c, 0), w)
    for c in range(int(info['dur'] / s16) + 1): hit[c] = hit.get(c, 0) + (.6 if c % 4 == 0 else .25 if c % 2 == 0 else 0)
    pcs = scale_pcs(ev); dur = info['dur']; N = int((dur + 2) * SR)
    L = [load_line('%s/%s_%d.flac' % (A.lines, A.prefix, i)) for i in range(12)]
    T = [hardtune(y, pcs, A.tune, A.shift) for y in L]                              # хард-тюн всех строк
    dry = np.zeros((N, 2), np.float32); dbl = np.zeros((N, 2), np.float32); oct_ = np.zeros((N, 2), np.float32); thr = np.zeros(N, np.float32); log = []
    def put(buf, y, t, g=1.0, pan=0.0):
        i = int(t * SR); n = min(len(y), N - i)
        if n <= 0: return
        buf[i:i + n, 0] += y[:n] * g * np.sqrt(.5 * (1 - pan)) * 1.414; buf[i:i + n, 1] += y[:n] * g * np.sqrt(.5 * (1 + pan)) * 1.414
    secs = info['sections']; vi = 0
    for s in secs:
        name, t0, t1 = s['name'], s['t0'], s['t1']; nb = int(round((t1 - t0) / bar))
        if name not in ('verse', 'hook'): continue
        idx = ([vi * 4 + j for j in range(4)] if name == 'verse' else [8, 9, 10, 11]); vv = vi
        if name == 'verse': vi = (vi + 1) % 2
        for j, li in enumerate(idx):
            if 2 * j >= nb: break
            t = t0 + 2 * j * bar + (s16 if name == 'hook' and j % 2 else 0.); y = T[li]; d = len(y) / SR; tgt = 1.75 * bar
            if d > tgt: y = stretch(y, max(.8, tgt / d))
            y = gwarp(y, t, s16, hit).copy()
            if name == 'verse' and vv == 1 and j < 2:                                     # куплет 2: «телефон» + краш на первых двух строках
                y = P(HighpassFilter(450), LowpassFilter(3200), Bitcrush(bit_depth=7), Gain(4))(y, SR).astype(np.float32)
            if name == 'hook' and j % 2 == 1:                                              # статтер: последний слог ×4 по 1/16
                k = int(s16 * SR); tail = y[-int(.12 * SR) - k:-int(.12 * SR)] if len(y) > k + int(.12 * SR) else y[-k:]
                st = np.concatenate([tail * (.85 ** r) for r in range(4)]); f = min(200, len(st) // 8); st[:f] *= np.linspace(0, 1, f); y = np.concatenate([y, st])
            if name == 'verse' and j == 3:                                                 # тейп-стоп в конце куплета
                n = min(len(y), int(.45 * SR)); seg = y[-n:]; ph = np.cumsum(np.linspace(1, .15, n)); idxs = np.clip(ph, 0, n - 1)
                y[-n:] = np.interp(idxs, np.arange(n), seg) * np.linspace(1, .2, n)
            put(dry, y, t)
            put(dbl, y, t + .014, .5, -.85); put(dbl, y, t + .021, .5, .85)               # стерео-дабл
            if name == 'hook':
                put(oct_, hardtune(y, pcs, 1, -12), t, .42, -.3); put(oct_, hardtune(y, pcs, 1, 12), t + .008, .22, .4)
                if j == 0:                                                                 # реверс-свелл перед хуком
                    rv = P(Reverb(room_size=.9, wet_level=1, dry_level=0, width=1))(np.pad(y[:int(.5 * SR)], (0, int(2 * SR))), SR)[::-1]
                    put(dry, rv[-int(1.2 * SR):] * .5, max(0, t - 1.2))
            tl = y[-int(.35 * SR):]; e = int(t * SR) + len(y)
            if e <= N: thr[e - len(tl):e] += tl * np.linspace(.3, 1, len(tl))           # хвост строки — в дилей-бросок
            log.append(dict(t=round(t, 2), sec=name, line=li, dur=round(d, 2)))
    ch = P(HighpassFilter(160), PeakFilter(300, -4.5, .8), Compressor(-20, 4, 4, 80), PeakFilter(3000, 4, .8), HighShelfFilter(9000, 2), PeakFilter(7000, -3, 1.5))
    v = ch(dry.T, SR); sat = P(Distortion(14), LowpassFilter(9000))(v, SR); v = v * .82 + sat * .16
    d2 = P(HighpassFilter(250), Chorus(rate_hz=.8, depth=.25, mix=.5), Compressor(-22, 4))(dbl.T, SR)
    o2 = P(HighpassFilter(140), PeakFilter(300, -4, .8), Phaser(rate_hz=.4, mix=.45), Compressor(-22, 3))(oct_.T, SR)
    eps = 60 / bpm
    dly = P(HighpassFilter(300), LowpassFilter(5000), Delay(delay_seconds=eps * .75, feedback=.45, mix=1.0))(np.stack([thr, thr]) * .9, SR)
    pp = np.stack([dly[0], np.roll(dly[1], int(eps * .375 * SR))])                       # пинг-понг
    bus = v + .6 * d2 + .8 * o2
    rev = P(HighpassFilter(300), Reverb(room_size=.62, damping=.45, wet_level=1, dry_level=0, width=1), LowpassFilter(7000))(bus, SR)
    out = bus + .55 * pp + .22 * rev; out = P(Compressor(-14, 2.5, 10, 120))(out, SR)
    out = out / (np.abs(out).max() + 1e-9) * .89
    sf.write(A.out + '/vox_fx_in.wav', out.T, SR, subtype='PCM_24')
    # сведение/мастер: цепочка голоса уже сделана -> chain = копия; уровень/провал бита/мастер — finish_mix
    R._vox_chain = lambda i, o, b: sf.write(o, sf.read(A.out + '/vox_fx_in.wav')[0], SR, subtype='PCM_24')
    mono = out.mean(0); sf.write(A.out + '/vox_dry_mono.wav', mono, SR)
    rep = R.mix(A.out + '/vox_dry_mono.wav', A.beat + '/beat.wav', A.out + '/m', bpm=bpm, target=A.lufs, vox_mid=6.5, dip=6, cap=5)
    json.dump(dict(rep, pcs=pcs, lines=log), open(A.out + '/report.json', 'w'), ensure_ascii=False, indent=1); print(rep, 'лад', pcs)


if __name__ == '__main__': main()
