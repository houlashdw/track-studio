#!/usr/bin/env python3
"""Свой голос (сухая речь пользователя) -> на бит локалки: подгонка слогов (vocal_styles.fit_rhythm) + стиль S1 (hyper-тюн WORLD) / S3 (lofi) + finish_mix.
python3 tools/vc_own.py <voice.wav> <beat_dir> <out_dir> --name own [--styles S1,S3] [--shift 0]
Голос не хранится в репо; выход — mp3 стилей и report.json (без текста)."""
import os, sys, json, shutil, argparse
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import vocal_styles as VS
ap = argparse.ArgumentParser(); ap.add_argument('voice'); ap.add_argument('beat'); ap.add_argument('out'); ap.add_argument('--name', default='own'); ap.add_argument('--styles', default='S1,S3')
ap.add_argument('--shift', type=int, default=0); ap.add_argument('--target', type=float, default=-9.5); ap.add_argument('--no-fit', action='store_true')
a = ap.parse_args(); os.makedirs(a.out, exist_ok=True); rep = {}
for s in a.styles.split(','):
    work = os.path.join(a.out, '_w_' + s); os.makedirs(work, exist_ok=True)
    bpm = json.load(open(os.path.join(a.beat, 'beat_info.json')))['bpm']
    c = VS.prep(a.voice, a.beat, work, float(bpm), a.shift, splice_bar=20)   # src_bpm = bpm бита: темп не трогаем, слоги подгоняет fit_rhythm
    r = {} if a.no_fit else VS.fit_rhythm(c, work, a.shift, log=lambda *x: None)
    fn, nm, vm, dip = VS.STY[s]; d = os.path.join(a.out, '_d_' + s); os.makedirs(d, exist_ok=True)
    v, inf = fn(c, d, lambda *x: None); m = VS.mixdown(c, v, d, s, vm, dip, a.target)
    stem = VS.WorldStem if False else None
    shutil.copy(os.path.join(d, 'mix.mp3'), os.path.join(a.out, '%s_%s.mp3' % (a.name, s)))
    import soundfile as sf; shutil.copy(os.path.join(d, 'vox.wav'), os.path.join(a.out, '%s_%s_vox.wav' % (a.name, s))); shutil.copy(os.path.join(d, 'beat.wav'), os.path.join(a.out, 'beat_%s.wav' % s))
    rep[s] = dict(fit=r, mix=m, **inf); shutil.rmtree(d, ignore_errors=True); shutil.rmtree(work, ignore_errors=True)
    print(s, json.dumps({k: rep[s][k] for k in ('mix',)}), flush=True)
json.dump(rep, open(os.path.join(a.out, '%s_report.json' % a.name), 'w'), indent=1, default=str)
