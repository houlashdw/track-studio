#!/usr/bin/env python3
"""song.mp3 -> vocals.mp3 (+ no_vocals) через demucs --two-stems=vocals. python3 split.py <song.mp3> <out> [модель=htdemucs]  (htdemucs_ft — точнее, ~4x медленнее)"""
import sys, os, subprocess, glob, shutil
s, o = sys.argv[1], sys.argv[2]
model = sys.argv[3] if len(sys.argv) > 3 else 'htdemucs'
r = subprocess.run([sys.executable, '-m', 'demucs', '-n', model, '--two-stems=vocals', '--mp3', '--mp3-bitrate', '320', '-d', 'cpu', '-o', o + '/dm', s])
if r.returncode: sys.exit('demucs failed')
for src, dst in (('vocals.mp3', 'vocals.mp3'), ('no_vocals.mp3', 'no_vocals.mp3')):
    f = glob.glob(o + '/dm/*/*/' + src)
    if f: shutil.copy(f[0], o + '/' + dst)
shutil.rmtree(o + '/dm', ignore_errors=True)
print(sorted(os.listdir(o)))
