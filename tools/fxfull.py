"""Жирные эффекты на готовый голос целиком (уже в ритме бита) + сведение/мастер под бит.
python3 tools/fxfull.py voice.wav beat.mp3 spec.json --out DIR [--tune .8] [--lufs -10]
spec.json — recreate.py analyze (bpm, phase, secs, key). Хук = секции 'hook'. Эффекты как у fxvox:
хард-тюн в лад, сатурация, стерео-дабл, октавы+фейзер на хуке, статтер концов фраз хука, тейп-стоп перед хуком,
реверс-свелл перед хуком, пинг-понг броски концов фраз, плейт. Сведение revoice.mix."""
import sys, os, json, argparse
import numpy as np, soundfile as sf, librosa
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fxvox as F, revoice as R
from pedalboard import HighpassFilter, LowpassFilter, Compressor, Distortion, PeakFilter, HighShelfFilter, Reverb, Delay, Phaser, Chorus, Gain
SR = 44100
MODES = {'minor': [0, 2, 3, 5, 7, 8, 10], 'dorian': [0, 2, 3, 5, 7, 9, 10], 'major': [0, 2, 4, 5, 7, 9, 11]}


def phrases(y, thr_db=-38, gap=.18):
    e = librosa.feature.rms(y=y, frame_length=2048, hop_length=441)[0]; on = 20 * np.log10(e + 1e-9) > np.max(20 * np.log10(e + 1e-9)) + thr_db
    P = []; i = 0; n = len(on); g = int(gap / .01)
    while i < n:
        if on[i]:
            j = i
            while j < n and (on[j] or on[j:j + g].any()): j += 1
            if j - i > 15: P.append((i * .01, j * .01))
            i = j
        else: i += 1
    return P


def main():
    a = argparse.ArgumentParser(); a.add_argument('voice'); a.add_argument('beat'); a.add_argument('spec'); a.add_argument('--out', required=True)
    a.add_argument('--tune', type=float, default=.8); a.add_argument('--lufs', type=float, default=-10.)
    A = a.parse_args(); os.makedirs(A.out, exist_ok=True); sp = json.load(open(A.spec)); bpm = sp['bpm']; bar = 240 / bpm; ph = sp['phase']; s16 = bar / 16
    pcs = [(sp['key']['root'] + i) % 12 for i in MODES.get(sp['key']['mode'], MODES['minor'])]
    y, _ = librosa.load(A.voice, sr=SR, mono=True); y = y / (np.abs(y).max() + 1e-9) * .8
    hooks = [(ph + s['b0'] * bar, ph + (s['b0'] + s['bars']) * bar) for s in sp['secs'] if s['name'] == 'hook']
    inhook = lambda t: any(h0 <= t < h1 for h0, h1 in hooks)
    v = F.hardtune(y, pcs, A.tune); N = len(v) + int(2 * SR); dry = np.zeros(N, np.float32); dry[:len(v)] = v
    PH = phrases(v); thr = np.zeros(N, np.float32); octL = np.zeros(N, np.float32)
    for (t0, t1) in PH:
        i0, i1 = int(t0 * SR), int(t1 * SR)
        tl = dry[max(i0, i1 - int(.35 * SR)):i1]; thr[i1 - len(tl):i1] += tl * np.linspace(.3, 1, len(tl))
        if inhook(t0):
            octL[i0:i1] += F.hardtune(dry[i0:i1].copy(), pcs, 1, -12)[:i1 - i0] * .42
            if (t1 - t0) > .8:                                                            # статтер последнего слога ×3 по 1/16
                k = int(s16 * SR); tail = dry[i1 - k:i1].copy(); f = min(150, k // 6); tail[:f] *= np.linspace(0, 1, f)
                for r in range(3):
                    j = i1 + r * k
                    if j + k < N: dry[j:j + k] += tail * (.8 ** (r + 1))
    for h0, _ in hooks:                                                                   # тейп-стоп перед хуком + реверс-свелл
        i = int(h0 * SR); n = int(.4 * SR)
        if i - n > 0:
            seg = dry[i - n:i].copy(); idx = np.cumsum(np.linspace(1, .15, n)); idx = np.clip(idx, 0, n - 1)
            dry[i - n:i] = np.interp(idx, np.arange(n), seg) * np.linspace(1, .2, n)
            src = dry[i:i + int(.5 * SR)]
            if len(src) > 100:
                rv = F.P(Reverb(room_size=.9, wet_level=1, dry_level=0, width=1))(np.pad(src, (0, int(2 * SR))), SR)[::-1]
                rv = rv[-int(1.2 * SR):] * .45; j = max(0, i - len(rv)); dry[j:i] += rv[-(i - j):]
    st = np.stack([dry, dry])
    dbl = np.stack([np.roll(dry, int(.014 * SR)), np.roll(dry, int(.021 * SR))]) * .5
    ch = F.P(HighpassFilter(160), PeakFilter(300, -4.5, .8), Compressor(-20, 4, 4, 80), PeakFilter(3000, 4, .8), HighShelfFilter(9000, 2), PeakFilter(7000, -3, 1.5))
    v2 = ch(st, SR); sat = F.P(Distortion(14), LowpassFilter(9000))(v2, SR); v2 = v2 * .82 + sat * .16
    d2 = F.P(HighpassFilter(250), Chorus(rate_hz=.8, depth=.25, mix=.5), Compressor(-22, 4))(dbl, SR)
    o2 = F.P(HighpassFilter(140), PeakFilter(300, -4, .8), Phaser(rate_hz=.4, mix=.45), Compressor(-22, 3))(np.stack([octL, octL]), SR)
    eps = 60 / bpm
    dly = F.P(HighpassFilter(300), LowpassFilter(5000), Delay(delay_seconds=eps * .75, feedback=.45, mix=1.0))(np.stack([thr, thr]) * .9, SR)
    pp = np.stack([dly[0], np.roll(dly[1], int(eps * .375 * SR))])
    bus = v2 + .6 * d2 + .8 * o2
    rev = F.P(HighpassFilter(300), Reverb(room_size=.62, damping=.45, wet_level=1, dry_level=0, width=1), LowpassFilter(7000))(bus, SR)
    out = bus + .55 * pp + .22 * rev; out = F.P(Compressor(-14, 2.5, 10, 120))(out, SR); out = out / (np.abs(out).max() + 1e-9) * .89
    sf.write(A.out + '/vox_fx_in.wav', out.T, SR, subtype='PCM_24')
    R._vox_chain = lambda i, o, b: sf.write(o, sf.read(A.out + '/vox_fx_in.wav')[0], SR, subtype='PCM_24')
    sf.write(A.out + '/vox_dry_mono.wav', out.mean(0), SR)
    rep = R.mix(A.out + '/vox_dry_mono.wav', A.beat, A.out + '/m', bpm=bpm, target=A.lufs, vox_mid=6.5, dip=6, cap=5)
    json.dump(dict(rep, pcs=pcs, phrases=len(PH), hooks=hooks), open(A.out + '/report.json', 'w'), indent=1); print(rep, 'фраз', len(PH))


if __name__ == '__main__': main()
