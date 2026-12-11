#!/usr/bin/env python3
"""Куски вокала (куплет V, хук C; по уже выбранным дублям) -> один вокал под бит seed 12: темп каждого куска к 142, EQ-матч по LTAS и
уровень к куплету, раскладка куплет/хук/куплет/хук с кроссфейдами 30 мс, бит под секции (fit_beat.arrange), тональность (chord_fix, голос <=±3).
python3 tools/replicate/chunks_fit.py <V.wav|mp3> <C.wav|mp3> <songV.mp3> <songC.mp3> <out> [--prompt "..." --seed 12]"""
import sys, os, json, shutil, subprocess, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'server', 'daw'))
import numpy as np, soundfile as sf, librosa
import fit_beat as fb, local_beat, track
from scipy.signal import fftconvolve

def load(p, sr=44100):
    y, _ = librosa.load(p, sr=sr, mono=True); return y

def active(x, sr):
    e = librosa.feature.rms(y=x, hop_length=512)[0]; return e > np.percentile(e, 95) * .06, e

def trim(x, sr):
    a, e = active(x, sr); i = np.where(a)[0]; s = max(0, i[0] * 512 - int(.03 * sr)); t = min(len(x), (i[-1] + 1) * 512 + int(.12 * sr)); return x[s:t]

def ltas(x, sr, n=2048):
    S = np.abs(librosa.stft(x, n_fft=n, hop_length=n // 4)) ** 2; a, _ = active(x, sr); a = a[:S.shape[1]]; S = S[:, :len(a)][:, a]
    return np.sqrt(S.mean(1) + 1e-12)

def eq_match(x, ref, sr, lim=4.0, n=2048):
    """FFT-фильтр: сглаженное отношение LTAS(ref)/LTAS(x), ±lim дБ, только 120 Гц..12 кГц"""
    r = 20 * np.log10(ltas(ref, sr, n) / ltas(x, sr, n)); k = np.ones(15) / 15; r = np.convolve(np.pad(r, 7, mode='edge'), k, 'valid'); r = np.clip(r, -lim, lim)
    fr = np.fft.rfftfreq(n, 1 / sr); r[fr < 120] = 0; r[fr > 12000] = 0; h = np.fft.irfft(10 ** (r / 20)); h = np.roll(h, n // 2) * np.hanning(n); 
    return fftconvolve(x, h, 'same'), float(np.abs(r).mean())

def rms_act(x, sr):
    a, _ = active(x, sr); e = librosa.feature.rms(y=x, hop_length=512)[0]; return float(np.median(e[a]))

def main():
    ap = argparse.ArgumentParser(); [ap.add_argument(n) for n in ('V', 'C', 'sV', 'sC', 'out')]; ap.add_argument('--prompt', default='phonk dark 808 distort'); ap.add_argument('--seed', type=int, default=12); a = ap.parse_args()
    O = a.out; os.makedirs(O, exist_ok=True); W = lambda n: os.path.join(O, n); R = {}; sr = 44100
    wav0, bi = local_beat.render(O + '/b0', a.prompt, a.seed); bpm = float(bi['bpm']); bar = 240 / bpm
    P = {}
    for nm, vp, sp in (('V', a.V, a.sV), ('C', a.C, a.sC)):
        x = load(vp); sb = fb.song_bpm(sp); f = max(.92, min(1.08, bpm / sb)); sf.write(W(nm + '_in.wav'), x, sr, subtype='PCM_24'); fb.rb(W(nm + '_in.wav'), W(nm + '_t.wav'), f)
        y = trim(load(W(nm + '_t.wav')), sr); P[nm] = y; R[nm] = dict(song_bpm=round(sb, 1), tempo=round(f, 4), dur=round(len(y) / sr, 1))
    # EQ-матч C к V (LTAS) и уровень C к V по медиане RMS звучащих кадров
    P['C'], dev = eq_match(P['C'], P['V'], sr); g = rms_act(P['V'], sr) / rms_act(P['C'], sr); P['C'] *= g; R['eq_dev_db'] = round(dev, 2); R['C_gain_db'] = round(20 * np.log10(g), 1)
    R['ltas_dist_db_before'] = None
    # раскладка по тактам: интро 4, куплет, хук, куплет, хук, аутро 4
    nv = int(np.ceil(len(P['V']) / sr / bar)); nc = int(np.ceil(len(P['C']) / sr / bar)); plan = [('intro', 4, 0), ('verse', nv, 0), ('hook', nc, 0), ('verse', nv, 8), ('hook', nc, 4), ('outro', 4, 0)]
    R['bars'] = dict(V=nv, C=nc)
    b_ext = W('beat0.wav'); bd, secs = fb.arrange(wav0, bi, b_ext, plan); n = int(bd * sr) + sr; out = np.zeros(n); cf = int(.03 * sr); seams = []
    for (nm, key) in (('verse', 'V'), ('hook', 'C'), ('verse', 'V'), ('hook', 'C')):
        pass
    order = [s for s in secs if s['name'] in ('verse', 'hook')]; seam_t = []
    for s_, key in zip(order, ('V', 'C', 'V', 'C')):
        y = P[key].copy(); o = int(s_['t0'] * sr); fi = np.hanning(2 * cf)[:cf]; y[:cf] *= fi; y[-cf:] *= fi[::-1]; end = min(len(out), o + len(y)); out[o:end] += y[:end - o]; seam_t.append(round(s_['t0'], 2))
    out = out[:int(bd * sr)]; sf.write(W('vox_dry.wav'), out, sr, subtype='PCM_24'); shutil.copy(b_ext, W('beat.wav')); bi_ext = dict(bpm=bpm, sections=secs, dur=bd); json.dump(bi_ext, open(W('beat_info.json'), 'w'))
    shn, h0, h1 = track.chord_fix(b_ext, W('vox_dry.wav')); xv = max(-3, min(3, shn)); XS = -(shn - xv); R.update(chord_shift=shn, vox_shift=xv, beat_shift=XS, fit0=h0, fit1=h1, seams_at_s=seam_t, beat_dur=round(bd, 1))
    if xv: fb.rb(W('vox_dry.wav'), W('vs.wav'), 1.0, xv); y, _ = sf.read(W('vs.wav')); y = y if y.ndim == 1 else y.mean(1); sf.write(W('vox_dry.wav'), np.pad(y, (0, max(0, len(out) - len(y))))[:len(out)], sr, subtype='PCM_24')
    if XS: w2, bi2 = local_beat.render(O + '/b1', a.prompt, a.seed, XS); fb.arrange(w2, bi2, W('beat.wav'), plan)
    json.dump(R, open(W('fit.json'), 'w'), indent=1); print(json.dumps(R))

if __name__ == '__main__': main()
