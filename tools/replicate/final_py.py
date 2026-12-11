#!/usr/bin/env python3
"""Python-сведение (finish_mix) стема voxfx.wav (connect_fx.py --throws) в двух вариантах: clean (чище) и alt (грязнее/шире).
python3 tools/replicate/final_py.py <dir>  -> <dir>/py_clean.mp3, py_alt.mp3"""
import sys, os, json, shutil, subprocess
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'server', 'daw'))
import numpy as np, soundfile as sf, track, ext_track
D = sys.argv[1]; info = json.load(open(D + '/beat_info.json')); bpm = float(info['bpm'])
def ch(args):
    return lambda i, o, b: subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', i, '-af', args % (60000 / b * .75), '-ac', '2', '-c:a', 'pcm_s24le', o], check=True)
CH = {'clean': ch('highpass=f=130,equalizer=f=320:t=q:w=1.1:g=-2,acompressor=threshold=-24dB:ratio=2.5:attack=8:release=120:makeup=3,equalizer=f=3000:t=q:w=1:g=2,equalizer=f=9000:t=q:w=.8:g=1.5,lowpass=f=14000,aecho=0.9:0.8:60|%.0f:0.12|0.12'),
      'alt': ch('highpass=f=150,equalizer=f=320:t=q:w=1.1:g=-3,acompressor=threshold=-26dB:ratio=4:attack=5:release=80:makeup=5,asoftclip=type=tanh:param=1.8,equalizer=f=2800:t=q:w=.9:g=3,equalizer=f=4500:t=q:w=1:g=2,equalizer=f=9000:t=q:w=.8:g=1.5,lowpass=f=15000,aecho=0.9:0.85:40|%.0f:0.16|0.2')}
for n in ('clean', 'alt'):
    W = lambda k, n=n: os.path.join(D, 'py_' + n, k); os.makedirs(D + '/py_' + n, exist_ok=True)
    shutil.copy(D + '/beat_fx.wav', W('beat.wav')); shutil.copy(D + '/voxfx.wav', W('vox.wav')); bdur = track.wav_dur(W('beat.wav'))
    if n == 'alt':   # лёгкий хардтюн .3
        r = track.autotune(W('vox.wav'), W('vt.wav'), 10, 'minor', .3)
        if r: os.replace(W('vt.wav'), W('vox.wav'))
    vv, g = ext_track.finish_mix(W, bpm, bdur, target=-9.5, want=-3.0, vox_mid=5.5, chain=CH[n], dip_stem=True, tp_max=-1.0)
    shutil.copy(W('mix.mp3'), D + '/py_%s.mp3' % n); print(n, round(vv, 1), round(g, 1))
