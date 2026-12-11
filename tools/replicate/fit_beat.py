#!/usr/bin/env python3
"""Подгонка вокала Replicate под бит локалки: темп (rubberband R2) -> тональность (голос <=±3, остальное — rootShift бита) ->
начало на такт -> сведение finish_mix. Два мастера: clean и alt. Без текста в логах.
python3 tools/replicate/fit_beat.py <dir с vocals.mp3> <out> [--prompt "..." --seed 12]"""
import sys, os, json, shutil, subprocess, argparse
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'server', 'daw'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import numpy as np, soundfile as sf, librosa
import track, ext_track, local_beat

def song_bpm(path, lo=125, hi=160):
    y, sr = librosa.load(path, sr=22050); oe = librosa.onset.onset_strength(y=y, sr=sr, hop_length=256); fps = sr / 256; best = (0, 0)
    for b in np.arange(lo, hi, .1):
        idx = np.arange(0, len(oe) - 1, fps * 60 / b); v = np.interp(idx, np.arange(len(oe)), oe).mean()
        best = max(best, (v, b))
    return float(best[1])

def rb(inp, out, tempo=1.0, pitch=0.0):
    a = ['rubberband', '-q', '-T', '%.5f' % tempo, '-p', '%.3f' % pitch, inp, out]   # R2 (без --fine: timemap/NaN)
    subprocess.run(a, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def extend_beat(wav, info, n_ext, out):
    """вставить копию (куплет+хук) перед аутро, чтобы бит покрыл вокал; шов на границе секций, кроссфейд 25 мс"""
    y, sr = sf.read(wav, always_2d=True); S = info['sections']; i = max(j for j, s in enumerate(S) if s['name'] == 'hook')
    a = int(S[i - 1]['t0'] * sr); b = int(S[i]['t1'] * sr); seg = y[a:b]; cf = int(.025 * sr); out_ = y[:b]
    for _ in range(n_ext):
        fade = np.linspace(0, 1, cf)[:, None]; seg2 = seg.copy(); out_ = np.concatenate([out_[:-cf], out_[-cf:] * (1 - fade) + seg2[:cf] * fade, seg2[cf:]])
    out_ = np.concatenate([out_[:-cf], y[b - cf:b] * 0 + out_[-cf:], y[b:]]) if False else np.concatenate([out_, y[b:]])
    sf.write(out, out_.astype(np.float32), sr, subtype='PCM_24'); return len(out_) / sr, (S[i]['t1'] - S[i - 1]['t0'])

PLAN = [('intro', 4, 0), ('verse', 14, 0), ('hook', 12, 0), ('verse', 7, 8), ('hook', 14, 2), ('outro', 4, 0)]   # (секция, тактов, смещение в пуле тактов)

def arrange(wav, info, out, plan=PLAN):
    """бит под раскладку вокала: секции из пула тактов исходного бита (куплеты A+B, хуки A+B), шов по такту, кроссфейд 20 мс"""
    y, sr = sf.read(wav, always_2d=True); S = info['sections']; bar = 240 / info['bpm']; pools = {}
    for q in S:
        nb = int(round((q['t1'] - q['t0']) / bar)); pools.setdefault(q['name'], []).append((q['t0'], nb))
    def bars(name, n, off):
        seq = [int(round(t0 * sr)) + int(round(k * bar * sr)) for t0, nb in pools[name] for k in range(nb)]; m = len(seq)
        return [seq[(off + i) % m] for i in range(n)]
    B = int(round(bar * sr)); out_ = []; secs = []; t = 0.0; cf = int(.02 * sr)
    for name, n, off in plan:
        a = [y[i:i + B] for i in bars(name, n, off)]; seg = np.concatenate(a); secs.append(dict(name=name, t0=round(t, 3), t1=round(t + len(seg) / sr, 3))); t += len(seg) / sr; out_.append(seg)
    z = out_[0]
    for sg in out_[1:]:
        f = np.linspace(0, 1, cf)[:, None]; z = np.concatenate([z[:-cf], z[-cf:] * (1 - f) + sg[:cf] * f, sg[cf:]]); 
    sf.write(out, z.astype(np.float32), sr, subtype='PCM_24'); return len(z) / sr, secs

def throws(x, sr, bpm, gain=.4):
    """эхо-броски хвостов фраз: последние .35 с перед паузой >=.3 с, три повтора по 3/16"""
    e = librosa.feature.rms(y=x, hop_length=512)[0]; t = librosa.times_like(e, sr=sr, hop_length=512); act = e > np.percentile(e, 95) * .06
    d = np.diff(act.astype(int)); en = t[1:][d == -1]; st = t[1:][d == 1]; out = x.copy(); dl = 60 / bpm * .75
    from scipy.signal import butter, sosfilt
    lp = butter(2, 3200, 'low', fs=sr, output='sos'); n = 0
    for k, e_ in enumerate(en):
        nxt = st[st > e_]; 
        if len(nxt) and nxt[0] - e_ < .3: continue
        a = int(max(0, e_ - .35) * sr); seg = sosfilt(lp, x[a:int(e_ * sr)]) * np.hanning(int(e_ * sr) - a)
        for r in (1, 2, 3):
            o = a + int(r * dl * sr); 
            if o + len(seg) < len(out): out[o:o + len(seg)] += seg * gain * (.55 ** (r - 1))
        n += 1
    return out, n

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('src'); ap.add_argument('out'); ap.add_argument('--prompt', default='phonk dark 808 distort'); ap.add_argument('--seed', type=int, default=12)
    a = ap.parse_args(); O = a.out; os.makedirs(O, exist_ok=True); W = lambda n: os.path.join(O, n); R = {}
    wav0, bi = local_beat.render(O + '/b0', a.prompt, a.seed); bpm = float(bi['bpm']); json.dump(bi, open(O + '/b0/info.json', 'w'), ensure_ascii=False, default=str)
    sb = song_bpm(a.src + '/song.mp3'); f = bpm / sb; f = max(.92, min(1.08, f)); R.update(song_bpm=round(sb, 1), beat_bpm=bpm, tempo_factor=round(f, 4))
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', a.src + '/vocals.mp3', '-ac', '1', '-ar', '44100', W('v0.wav')], check=True)
    rb(W('v0.wav'), W('v1.wav'), f)
    # начало куплета на такт: первая фонация -> t0 куплета бита; ведущая тишина убирается
    x, sr = sf.read(W('v1.wav')); x = x if x.ndim == 1 else x.mean(1)
    e = librosa.feature.rms(y=x, hop_length=256)[0]; on = int(np.argmax(e > np.percentile(e, 95) * .06) * 256)
    vs = [s for s in bi['sections'] if s['name'] == 'verse'][0]['t0']; x = np.concatenate([np.zeros(int(vs * sr)), x[max(0, on - int(.03 * sr)):]]) ; R['vox_on_s'] = round(on / sr, 2); R['verse_t0'] = round(vs, 2)
    sf.write(W('v2.wav'), x.astype(np.float32), sr, subtype='PCM_24'); vdur = len(x) / sr
    # бит под раскладку вокала (куплет/хук по паузам вокала), вокал начинается с такта 4
    b_ext = W('beat0.wav'); bd, asecs = arrange(wav0, bi, b_ext); bi_ext = dict(bpm=bpm, sections=asecs, dur=bd); R.update(beat_dur=round(bd, 1), vox_dur=round(vdur, 1), sections=asecs)
    # тональность
    shn, h0, h1 = track.chord_fix(b_ext, W('v2.wav')); xv = max(-3, min(3, shn)); XS = -(shn - xv); R.update(chord_shift=shn, vox_shift=xv, beat_shift=XS, fit0=h0, fit1=h1)
    if xv: rb(W('v2.wav'), W('v3.wav'), 1.0, xv); (lambda y, s_: sf.write(W('v3.wav'), y[:len(x)] if y.ndim == 1 else y[:len(x)].mean(1), s_, subtype='PCM_24'))(*sf.read(W('v3.wav')))
    else: shutil.copy(W('v2.wav'), W('v3.wav'))
    if XS:
        w2, bi2 = local_beat.render(O + '/b1', a.prompt, a.seed, XS); arrange(w2, bi2, b_ext); bi = bi2
    k0, md, _ = ext_track.key_from_info(bi); R['key'] = '%s %s' % (track.NOTE[k0], md) if k0 is not None else '?'
    # карман: фаза сетки
    bp, bR = track.grid_phase(b_ext, bpm, delta=.2); vp, vR = track.grid_phase(W('v3.wav'), bpm); st = 15000 / bpm; dt = ((bp - vp + st / 2) % st) - st / 2; R.update(grid_dt_ms=round(dt), vox_R=round(vR, 2))
    y, sv = sf.read(W('v3.wav'))
    if vR > .25 and bR > .4 and 8 < abs(dt) <= 40:
        n = int(round(abs(dt) / 1000 * sv)); z = np.zeros(n); y = np.concatenate([z, y[:-n]]) if dt > 0 else np.concatenate([y[n:], z]); R['nudged'] = True
    shutil.copy(b_ext, W('beat.wav')); sf.write(W('vox_dry.wav'), y, sv, subtype='PCM_24'); json.dump(bi_ext, open(W('beat_info.json'), 'w')); json.dump(R, open(O + '/fit.json', 'w'), indent=1); print(json.dumps(R))

if __name__ == '__main__': main()
