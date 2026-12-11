#!/usr/bin/env python3
"""voxstyle: стилизованный голос-инструмент (вокодер / хардтюн / чопы / лофи-шёпот).
python3 tools/voxstyle_cli.py --style vocoder|hardtune|chops|lofi --beat <dir local_beat> --pick pick.json --song song.json --out <dir> [--metrics --text-verse f --text-hook f]
pick.json/song.json — как у rapfit_cli (тексты только в /tmp, в репо их нет). --metrics: listen.py (стемы), попадание в лад (pyin + хрома), recall Whisper (инфо)."""
import os, sys, json, argparse, subprocess
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'server', 'daw')); sys.path.insert(0, os.path.join(ROOT, 'server')); sys.path.insert(0, os.path.join(ROOT, 'tools'))
import numpy as np, soundfile as sf, librosa


def inscale(stem, k0, scale, extra_pcs=()):
    """доля озвученных кадров (pyin) с высотой в ладу: round(MIDI) в ладу; жёстко — в пределах 35 цент от ступени. Случайная высота: ~58 % / ~41 %.
    chroma: доля энергии хромы в звуках лада (случайно 58 %)"""
    x, sr = librosa.load(stem, sr=22050, mono=True)
    f0, vf, vp = librosa.pyin(x, fmin=70, fmax=1100, sr=sr, frame_length=2048, hop_length=512); ok = vf & (vp > .5) & np.isfinite(f0)
    pcs = {(k0 + s) % 12 for s in scale}
    if ok.sum() < 20: r = dict(n=int(ok.sum()))
    else:
        m = librosa.hz_to_midi(f0[ok]); mr = np.round(m); r = dict(n=int(ok.sum()), loose=round(float(np.mean([int(q) % 12 in pcs for q in mr])), 3),
                                                                   tight=round(float(np.mean([(int(q) % 12 in pcs) and abs(a - q) <= .35 for a, q in zip(m, mr)])), 3),
                                                                   voiced_frac=round(float(ok.mean()), 3), f0_range_st=round(float(np.percentile(m, 95) - np.percentile(m, 5)), 1))
        if extra_pcs: r['loose_plus_lead'] = round(float(np.mean([int(q) % 12 in (pcs | set(extra_pcs)) for q in mr])), 3)
    from scipy.signal import butter, sosfilt
    ch = librosa.feature.chroma_cqt(y=sosfilt(butter(4, 700, 'low', fs=sr, output='sos'), x), sr=sr, fmin=librosa.note_to_hz('C2'), n_octaves=5); e = ch.sum(1); r['chroma'] = round(float(sum(e[p] for p in pcs) / e.sum()), 3)
    if extra_pcs: r['chroma_plus_lead'] = round(float(sum(e[p] for p in pcs | set(extra_pcs)) / e.sum()), 3)
    return r


def recall(stem, pick, song, beat_dir, lang='ru'):
    import rapfit as R, asr_meter as A, difflib
    ev = json.load(open(os.path.join(beat_dir, 'beat_events.json'))); x, sr = sf.read(stem, always_2d=True); x = x.mean(1).astype(np.float32); res = {}
    for name in ('verse', 'hook'):
        ref = ' '.join(pick[i]['text'] for i in song[name]); hs = []; seg_len = 7.0; t = 0.
        # у окна голос идёт: куплет после 2 тактов, хук после куплета; режем весь стем на куски 7 с и считаем по всем (одна расшифровка на всё)
        res[name] = ref
    hs = []; t = 0.
    while t < len(x) / sr:
        seg = x[int(t * sr):int(min(t + 7, len(x) / sr) * sr)]
        if len(seg) > sr: h = A.transcribe(seg, sr, lang, 'small'); hs.append(h if isinstance(h, str) else str(h))
        t += 6.
    hw = R.tl_words(' '.join(hs)); out = {}
    for name in ('verse', 'hook'):
        rw = R.tl_words(res[name]); out[name] = round(float(np.mean([any(difflib.SequenceMatcher(None, w, v).ratio() >= .72 for v in hw) for w in rw])), 3) if rw else 0.
    return out


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--style', required=True, choices=['vocoder', 'hardtune', 'chops', 'lofi']); ap.add_argument('--beat', required=True)
    ap.add_argument('--pick', required=True); ap.add_argument('--song', required=True); ap.add_argument('--out', required=True); ap.add_argument('--metrics', action='store_true'); ap.add_argument('--target', type=float, default=-9.3)
    a = ap.parse_args(); import voxstyle as VS
    rep = VS.run(a.style, a.beat, a.pick, a.song, a.out, a.target); print(json.dumps(rep, ensure_ascii=False))
    if a.metrics:
        W = lambda n: os.path.join(a.out, n); bi = json.load(open(os.path.join(a.beat, 'beat_info.json'))); import ext_track, rapmel as RM
        k0, md, mn = ext_track.key_from_info(bi); sc = RM.scale_for(mn); ev = json.load(open(os.path.join(a.beat, 'beat_events.json')))
        from collections import Counter
        cnt = Counter(int(m) % 12 for t, d, m, v in ev['lead']); extra = {p for p, k in cnt.items() if k / sum(cnt.values()) >= .05}
        subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'listen.py'), W('mix.mp3'), '--voice', W('vox_fx.mp3'), '--music', W('beat.mp3'), '--no-asr', '--json', W('listen.json')], check=False, capture_output=True)
        m = dict(scale=inscale(W('vox_fx.mp3'), k0, sc, extra)); pick = json.load(open(a.pick)); song = json.load(open(a.song)); m['recall'] = recall(W('vox_fx.mp3'), pick, song, a.beat)
        json.dump(m, open(W('metrics.json'), 'w'), ensure_ascii=False, indent=1); print(json.dumps(m, ensure_ascii=False))
