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
    # бит под длину вокала
    bar = 240 / bpm; S = bi['sections']; tail = S[-1]['t1'] - S[-1]['t0']; need = vdur + 1.5 - (S[-1]['t0']) ; n_ext = 0
    seg_len = None
    b_ext = W('beat0.wav'); shutil.copy(wav0, b_ext)
    while True:
        bd, seg_len = extend_beat(wav0, bi, n_ext, b_ext) if n_ext else (S[-1]['t1'], 0)
        if bd >= vdur + tail * .3 + 1 or n_ext >= 3: break
        n_ext += 1
    if not n_ext: shutil.copy(wav0, b_ext)
    R.update(beat_ext=n_ext, beat_dur=round(bd, 1), vox_dur=round(vdur, 1))
    # тональность
    shn, h0, h1 = track.chord_fix(b_ext, W('v2.wav')); xv = max(-3, min(3, shn)); XS = -(shn - xv); R.update(chord_shift=shn, vox_shift=xv, beat_shift=XS, fit0=h0, fit1=h1)
    if xv: rb(W('v2.wav'), W('v3.wav'), 1.0, xv); (lambda y, s_: sf.write(W('v3.wav'), y[:len(x)] if y.ndim == 1 else y[:len(x)].mean(1), s_, subtype='PCM_24'))(*sf.read(W('v3.wav')))
    else: shutil.copy(W('v2.wav'), W('v3.wav'))
    if XS:
        w2, bi2 = local_beat.render(O + '/b1', a.prompt, a.seed, XS); extend_beat(w2, bi2, n_ext, b_ext) if n_ext else shutil.copy(w2, b_ext); bi = bi2
    k0, md, _ = ext_track.key_from_info(bi); R['key'] = '%s %s' % (track.NOTE[k0], md) if k0 is not None else '?'
    # карман: фаза сетки
    bp, bR = track.grid_phase(b_ext, bpm, delta=.2); vp, vR = track.grid_phase(W('v3.wav'), bpm); st = 15000 / bpm; dt = ((bp - vp + st / 2) % st) - st / 2; R.update(grid_dt_ms=round(dt), vox_R=round(vR, 2))
    y, sv = sf.read(W('v3.wav'))
    if vR > .25 and bR > .4 and 8 < abs(dt) <= 40:
        n = int(round(abs(dt) / 1000 * sv)); z = np.zeros(n); y = np.concatenate([z, y[:-n]]) if dt > 0 else np.concatenate([y[n:], z]); R['nudged'] = True
    json.dump(R, open(O + '/fit.json', 'w'), indent=1)
    for name in ('clean', 'alt'):
        D = os.path.join(O, name); os.makedirs(D, exist_ok=True); Wn = lambda n, D=D: os.path.join(D, n); shutil.copy(b_ext, Wn('beat.wav')); v = y.copy(); sr = sv; info = {}
        if name == 'alt':
            sf.write(Wn('vt.wav'), v, sr, subtype='PCM_24'); r = track.autotune(Wn('vt.wav'), Wn('vt2.wav'), k0, md, .3)
            if r: v, _ = sf.read(Wn('vt2.wav')); v = v if v.ndim == 1 else v.mean(1)
            v, nt = throws(v, sr, bpm, .4); info['throws'] = nt; info['autotune'] = bool(r)
            d = int(.011 * sr); L = v; Rr = np.concatenate([np.zeros(d), v[:-d]]) * .9; v = np.stack([L, Rr], 1)   # Haas-ширина
        sf.write(Wn('vox.wav'), v, sr, subtype='PCM_24')
        if name == 'clean':
            chain = lambda i, o, b: subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', i, '-af', 'highpass=f=130,equalizer=f=320:t=q:w=1.1:g=-2,acompressor=threshold=-24dB:ratio=2.5:attack=8:release=120:makeup=3,equalizer=f=3000:t=q:w=1:g=2,equalizer=f=9000:t=q:w=.8:g=1.5,lowpass=f=14000,aecho=0.9:0.8:60|%.0f:0.12|0.12' % (60000 / b * .75), '-ac', '2', '-c:a', 'pcm_s24le', o], check=True)
        else:
            chain = lambda i, o, b: subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', i, '-af', 'highpass=f=150,equalizer=f=320:t=q:w=1.1:g=-3,acompressor=threshold=-26dB:ratio=4:attack=5:release=80:makeup=5,asoftclip=type=tanh:param=1.8,equalizer=f=2800:t=q:w=.9:g=3,equalizer=f=4500:t=q:w=1:g=2,equalizer=f=9000:t=q:w=.8:g=1.5,lowpass=f=15000,aecho=0.9:0.85:40|%.0f:0.16|0.2' % (60000 / b * .75), '-ac', '2', '-c:a', 'pcm_s24le', o], check=True)
        vv, g = ext_track.finish_mix(Wn, bpm, bd, target=-9.5, want=-3.0, vox_mid=5.5, chain=chain, dip_stem=True, tp_max=-1.0)
        info.update(vox_db=round(vv, 1), gain=round(g, 1)); R[name] = info
        for src, dst in (('mix.mp3', 'mix_%s.mp3' % name),): shutil.copy(Wn(src), W(dst))
    shutil.copy(W('clean/vox_fx.mp3'), W('vox.mp3')); json.dump(R, open(O + '/fit.json', 'w'), indent=1); print(json.dumps(R))

if __name__ == '__main__': main()
