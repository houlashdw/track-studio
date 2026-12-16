"""Русский «гид» для смены голоса: строки банка P2 (ElevenLabs, уже озвучены, посимвольные тайминги)
ложатся слогами на ноты вокала Suno (an.json из revoice.py analyze), высота = мелодия Suno.
Выход — сухой wav (WORLD), дальше Seed-VC (kvc.yml) с референсом P2 убирает «вокодерность».
python3 tools/ruguide.py an.json /tmp/bank_ru out.wav [--seed 1]
"""
import sys, os, json, argparse, re
import numpy as np, soundfile as sf, librosa, pyworld as pw
sys.path.insert(0, os.path.dirname(__file__))
import revoice as R, femsing as FS
from femsing2 import pitch_curve
SR = 32000; FP = .005; VOW = set('аеёиоуыэюя')


def bank_lines(d):
    M = json.load(open(os.path.join(d, 'manifest.json'))); out = []
    for b in M['blocks']:
        if b['kind'] == 'adlib': continue
        j = json.load(open(os.path.join(d, b['id'] + '.json')))['alignment']
        ch, t0, t1 = j['characters'], j['character_start_times_seconds'], j['character_end_times_seconds']
        cur = []
        for i, c in enumerate(ch + ['\n']):
            if c == '\n':
                if cur:
                    txt = ''.join(ch[k] for k in cur).strip(); v = [(t0[k], t1[k]) for k in cur if ch[k].lower() in VOW]
                    if len(v) >= 3: out.append(dict(blk=b['id'], text=txt, a=t0[cur[0]], b=t1[cur[-1]], vow=v))
                cur = []
            else: cur.append(i)
    return out


def main():
    p = argparse.ArgumentParser(); p.add_argument('an'); p.add_argument('bank'); p.add_argument('out'); p.add_argument('--seed', type=int, default=1)
    p.add_argument('--lo', type=float, default=55); p.add_argument('--hi', type=float, default=74); p.add_argument('--fill', type=float, default=.8); p.add_argument('--shift', type=float, default=0)
    A = p.parse_args(); rng = np.random.default_rng(A.seed); an = json.load(open(A.an)); L = bank_lines(A.bank)
    notes = [dict(n) for n in an['notes'] if n['t1'] - n['t0'] >= .09]
    for n in notes: n['m'] = FS.midi_fold(R.snap_scale(n['midi'], an['scale']) + A.shift, A.lo, A.hi)
    tot = int((notes[-1]['t1'] + 1.) / FP); P = pitch_curve(notes, tot)
    cache = {}; SPg = APg = None; F0g = np.zeros(tot); used = []; log = []
    for ph in FS.phrases(notes):
        for chn in FS.split_long(ph, 12):
            N = len(chn); want = max(3, int(round(N * A.fill)))
            cand = [l for l in L if len(l['vow']) <= N and l['text'] not in used[-25:]] or [l for l in L if len(l['vow']) <= N] or [min(L, key=lambda l: len(l['vow']))]
            l = min(cand, key=lambda l: abs(len(l['vow']) - want) + rng.random() * .8); used.append(l['text']); S = len(l['vow'])
            if S > N: continue
            ns = FS.merge_to(chn, S)
            if l['blk'] not in cache:
                y, _ = librosa.load(os.path.join(A.bank, l['blk'] + '.mp3'), sr=SR, mono=True); x = y.astype(np.float64)
                f0, t = pw.harvest(x, SR, f0_floor=90, f0_ceil=700, frame_period=FP * 1000); sp = pw.cheaptrick(x, f0, t, SR); ap = pw.d4c(x, f0, t, SR)
                cache[l['blk']] = (f0, sp, ap)
            f0, sp, ap = cache[l['blk']]
            if SPg is None: SPg = np.full((tot, sp.shape[1]), 1e-10); APg = np.ones((tot, ap.shape[1]))
            # якоря src→out
            src = []; dst = []; V = l['vow']; lead = max(0., V[0][0] - l['a'])
            k0 = min(1., .12 / max(lead, 1e-3)); src += [l['a'], V[0][0]]; dst += [ns[0]['t0'] - lead * k0, ns[0]['t0']]
            for i in range(S):
                vs, ve = V[i]; t0 = ns[i]['t0']; te = ns[i + 1]['t0'] if i + 1 < S else ns[i]['t1']
                cs = V[i + 1][0] if i + 1 < S else l['b']; c = max(cs - ve, 0.)
                k = min(1., .55 * (te - t0) / max(c, 1e-3)); ve_o = max(t0 + .04, te - c * k)
                if i: src.append(vs); dst.append(t0)
                src += [ve, cs]; dst += [ve_o, te]
            src = np.array(src); dst = np.array(dst)
            for j in range(1, len(dst)): dst[j] = max(dst[j], dst[j - 1] + 1e-3); src[j] = max(src[j], src[j - 1] + 1e-4)
            O = np.arange(int(dst[0] / FP), min(int(dst[-1] / FP), tot)); Sx = np.interp(O * FP, dst, src) / FP
            Sx = np.clip(Sx, 0, len(f0) - 1); lo = np.floor(Sx).astype(int); hi = np.minimum(lo + 1, len(f0) - 1); w = (Sx - lo)[:, None]
            SPg[O] = np.exp((1 - w) * np.log(sp[lo] + 1e-12) + w * np.log(sp[hi] + 1e-12)); APg[O] = (1 - w) * ap[lo] + w * ap[hi]
            fs_ = f0[lo]; vo = (fs_ > 0) & (f0[hi] > 0)
            med = np.median(f0[(f0 > 0)][:20000]) if (f0 > 0).any() else 200.
            dev = np.where(vo, 12 * np.log2(np.maximum(fs_, 1) / med), 0.); dev = np.clip(dev - np.convolve(dev, np.ones(40) / 40, 'same'), -1.5, 1.5)
            F0g[O] = np.where(vo, 440 * 2 ** ((P[O] + .25 * dev - 69) / 12), 0.)
            log.append('%.2f  %d нот → %d слогов  %s' % (ns[0]['t0'], N, S, l['text']))
    y = pw.synthesize(F0g, SPg, APg, SR, FP * 1000).astype(np.float32)
    y = y / (np.abs(y).max() + 1e-9) * .8; sf.write(A.out, y, SR)
    open(A.out + '.txt', 'w').write('\n'.join(log)); print('ok', A.out, len(log), 'фраз')


if __name__ == '__main__': main()
