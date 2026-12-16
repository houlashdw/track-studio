"""Манера подачи из вокалов Suno → статистика (без самих мелодий) для приложения.
python3 tools/suno_style.py VOC_DIR MIX_DIR out.json
VOC_DIR: s_<имя>_voc.wav (Demucs), MIX_DIR: <имя>.mp3 (полный микс, для темпа/тональности).
Песни внутри длинных записей режутся по тишине микса (≥1,8 с). На каждую: темп (librosa beat), фаза, тоника (Крумхансл),
ноты голоса (revoice.analyze: pyin), фразы (пауза > .25 с). Собираем только распределения: IOI и длительности в 16-х (марковские
цепочки 1-го порядка), интервалы в ступенях лада (цепочка 2-го порядка), длина фраз в слогах/долях, где фраза начинается в такте,
куда идёт конец фразы, подъезд к ноте (scoop), вибрато, «запаздывание» относительно сетки, плотность слогов, диапазон."""
import sys, os, json, glob, tempfile
import numpy as np, soundfile as sf, librosa
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import revoice as R
MAJ = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88]); MIN = np.array([6.33, 2.68, 3.52, 5.38, 2.6, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])
STEPS = {'min': [0, 2, 3, 5, 7, 8, 10], 'maj': [0, 2, 4, 5, 7, 9, 11]}


def songs(mix, sr):
    e = librosa.feature.rms(y=mix, frame_length=4096, hop_length=2048)[0]; db = 20 * np.log10(e + 1e-9); thr = np.percentile(db, 95) - 35
    q = db < thr; segs = []; s = 0; i = 0; n = len(q); g = int(1.8 * sr / 2048)
    while i < n:
        if q[i]:
            j = i
            while j < n and q[j]: j += 1
            if j - i >= g:
                if (i - s) * 2048 / sr > 30: segs.append((s * 2048, i * 2048))
                s = j
            i = j
        else: i += 1
    if (n - s) * 2048 / sr > 30: segs.append((s * 2048, n * 2048))
    return segs


def key_of(y, sr):
    c = librosa.feature.chroma_cqt(y=librosa.effects.harmonic(y), sr=sr).mean(1); best = (-9, 0, 'min')
    for t in range(12):
        for nm, P in (('maj', MAJ), ('min', MIN)):
            r = np.corrcoef(np.roll(P, t), c)[0, 1]
            if r > best[0]: best = (r, t, nm)
    return best[1], best[2]


def deg(m, ton, md):
    st = STEPS[md]; x = int(round(m)) - ton; o, pc = divmod(x, 12); d = min(range(7), key=lambda i: min(abs(st[i] - pc), 12 - abs(st[i] - pc))); return o * 7 + d


def main(vd, md, out):
    from collections import Counter, defaultdict
    ioi1 = defaultdict(Counter); dur = Counter(); iv2 = defaultdict(Counter); ph_n = []; ph_beats = []; ph_start = Counter(); ph_end = Counter(); ph_rng = []
    scoop = []; vib = []; lag = []; rate = []; gap = Counter(); held = []; meta = []
    for vf in sorted(glob.glob(vd + '/*_voc.*')):
        name = os.path.basename(vf)[2:].rsplit('_voc',1)[0]; mp = os.path.join(md, name + '.mp3')
        if not os.path.exists(mp): continue
        mix, sr = librosa.load(mp, sr=11025, mono=True); SG = songs(mix, sr); del mix; sr = 22050
        chunks = []
        for a0, b0 in SG:
            a0 *= 2; b0 *= 2
            for a in range(a0, max(a0 + 1, b0 - 20 * sr), 45 * sr): chunks.append((a, min(b0, a + 45 * sr)))
        for a, b in chunks:
            seg = librosa.load(mp, sr=sr, mono=True, offset=a / sr, duration=(b - a) / sr)[0]
            vseg = librosa.load(vf, sr=sr, mono=True, offset=a / sr, duration=(b - a) / sr)[0]
            if np.sqrt(np.mean(vseg ** 2)) < 1e-3: continue
            tempo, beats = librosa.beat.beat_track(y=seg, sr=sr, units='time', start_bpm=110)
            bpm = float(np.atleast_1d(tempo)[0])
            while bpm < 75: bpm *= 2
            while bpm > 170: bpm /= 2
            if len(beats) < 8: continue
            s16 = 60 / bpm / 4; pb = 60 / bpm; phase = float(np.angle(np.exp(2j * np.pi * beats / pb).mean()) / (2 * np.pi) * pb) % pb
            ton, mo = key_of(seg, sr)
            d = tempfile.mkdtemp(); p = d + '/v.wav'; sf.write(p, vseg, sr)
            A = R.analyze(p, bpm=bpm, phase=phase, tonic=ton, log=lambda *x: None); os.remove(p)
            N = A['notes']; f0 = np.array(A['f0m'], float); print(name, a // sr, round(bpm, 1), ton, mo, len(N), flush=True)
            if len(N) < 20: continue
            meta.append(dict(src=name, t=round(a / sr), dur=round((b - a) / sr), bpm=round(bpm, 1), key='%d%s' % (ton, mo), notes=len(N)))
            P = [[N[0]]]
            for x, y in zip(N, N[1:]): (P.append([y]) if y['t0'] - x['t1'] > .25 else P[-1].append(y))
            for x, y in zip(N, N[1:]):
                gg = y['t0'] - x['t1']
                if gg > .25: gap[min(16, int(round(gg / s16)))] += 1
            for p_ in P:
                if len(p_) < 2: continue
                st = [int(round((n['t0'] - phase) / s16)) for n in p_]; du = [max(1, int(round((n['t1'] - n['t0']) / s16))) for n in p_]; dg = [deg(n['midi'], ton, mo) for n in p_]
                ph_n.append(len(p_)); bt = (st[-1] + du[-1] - st[0]) / 4; ph_beats.append(round(bt, 2)); ph_start[st[0] % 4] += 1; ph_end[dg[-1] - dg[0]] += 1; ph_rng.append(max(dg) - min(dg))
                if bt > 0: rate.append(len(p_) / bt)
                prev = 'S'
                for x, y in zip(st, st[1:]): k = min(8, y - x); ioi1[prev][k] += 1; prev = k
                ioi1[prev]['E'] += 1
                for k, x in enumerate(du): dur[('L' if k == len(du) - 1 else 'M') + str(min(8, x))] += 1
                pv = ('S', 'S')
                for x, y in zip(dg, dg[1:]): k = max(-7, min(7, y - x)); iv2['%s,%s' % pv][k] += 1; pv = (pv[1], k)
                held.append(du[-1])
                for n in p_:
                    lag.append(n['grid_err_ms'])
                    s_ = f0[n['a']:n['b']]; s_ = s_[s_ > 0]
                    if len(s_) >= 8: m = np.median(s_); scoop.append(float(np.median(s_[:6]) - m))
                    if len(s_) > 70: x_ = s_[12:] - np.convolve(s_[12:], np.ones(25) / 25, 'same'); vib.append(float(np.std(x_[12:-12]) * 141))
    C = lambda c: {str(k): v for k, v in c.items()}
    S = dict(v=1, songs=meta, n_phr=len(ph_n), ioi={k: C(v) for k, v in ioi1.items()}, dur=C(dur), iv={k: C(v) for k, v in iv2.items()},
             ph_n=np.percentile(ph_n, [10, 25, 50, 75, 90]).round(1).tolist(), ph_beats=np.percentile(ph_beats, [10, 25, 50, 75, 90]).round(2).tolist(),
             ph_start=C(ph_start), ph_end=C(ph_end), ph_rng=np.percentile(ph_rng, [25, 50, 75]).round(1).tolist(), gap16=C(gap),
             rate=np.percentile(rate, [25, 50, 75]).round(2).tolist(), held16=np.percentile(held, [25, 50, 75, 90]).round(1).tolist(),
             scoop=np.percentile(scoop, [10, 25, 50, 75, 90]).round(2).tolist(), vib_c=np.percentile(vib, [25, 50, 75]).round(1).tolist() if vib else [0, 0, 0],
             lag_ms=np.percentile(lag, [25, 50, 75]).round(1).tolist())
    json.dump(S, open(out, 'w'), ensure_ascii=False); print(json.dumps({k: S[k] for k in S if k not in ('ioi', 'iv', 'dur')}, ensure_ascii=False)[:2000])


if __name__ == '__main__': main(*sys.argv[1:4])
