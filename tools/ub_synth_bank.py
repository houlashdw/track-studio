#!/usr/bin/env python3
"""Генератор ТЕСТОВОГО банка из синтетических лупов (синус/пила/шум; не из пака): python3 tools/ub_synth_bank.py OUT_DIR [N_mel] [N_drum]
Формат тот же, что у tools/bank_build.py (bank.zip: bank.json + ogg/*.ogg). Известные ключ/лад/темп — для проверки подгонки."""
import os, sys, json, zipfile, subprocess, random
import numpy as np
NOTES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']; SC = {'minor': [0, 2, 3, 5, 7, 8, 10], 'major': [0, 2, 4, 5, 7, 9, 11]}; SR = 44100
def ogg(y, path):
    p = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'f32le', '-ar', str(SR), '-ac', '1', '-i', '-', '-c:a', 'libvorbis', '-q:a', '4', path], stdin=subprocess.PIPE); p.communicate(np.ascontiguousarray(y, '<f4').tobytes())
def mel(bpm, key, mode, bars, R):
    bar = 240 / bpm; n = int(bar * bars * SR); t = np.arange(n) / SR; y = np.zeros(n); sc = SC[mode]; root = 48 + key
    for b in range(bars * 4):   # четвертные: арпеджио из ступеней лада
        d = [0, 2, 4, 2][b % 4] if b % 8 < 4 else [4, 2, 0, 1][b % 4]; m = root + sc[d % 7] + 12 * (d // 7); f = 440 * 2 ** ((m - 69) / 12); a = int(b * bar / 4 * SR); e = min(n, a + int(bar / 4 * SR)); tt = t[a:e] - t[a]
        env = np.exp(-tt * 4) * np.minimum(1, tt * 400); y[a:e] += env * (np.sin(2 * np.pi * f * tt) + .3 * np.sin(4 * np.pi * f * tt))
    return .4 * y / max(1e-6, np.abs(y).max())
def drum(bpm, bars, R):
    bar = 240 / bpm; n = int(bar * bars * SR); y = np.zeros(n)
    for s in range(bars * 16):
        a = int(s * bar / 16 * SR); L = int(.04 * SR); w = np.random.RandomState(s).randn(L) * np.exp(-np.arange(L) / (.008 * SR)) * (.5 if s % 2 else .25); y[a:a + L] += w[:max(0, min(L, n - a))] if a + L <= n else w[:n - a]
        if s % 4 == 0: k = int(.12 * SR); tt = np.arange(k) / SR; y[a:a + k] += (np.sin(2 * np.pi * 55 * tt * (1 + 2 * np.exp(-tt * 40))) * np.exp(-tt * 18))[:max(0, min(k, n - a))] if a + k <= n else 0
    return .5 * y / max(1e-6, np.abs(y).max())
if __name__ == '__main__':
    O = sys.argv[1]; nm = int(sys.argv[2]) if len(sys.argv) > 2 else 40; nd = int(sys.argv[3]) if len(sys.argv) > 3 else 12; R = random.Random(5); os.makedirs(O + '/ogg', exist_ok=True); items = []
    for i in range(nm):
        bpm = R.choice([70, 75, 80, 90, 120, 130, 135, 140, 145, 150, 155, 160, 170]) + R.uniform(-1.5, 1.5); key = R.randrange(12); mode = R.choice(['minor', 'minor', 'major']); bars = R.choice([2, 4, 4])
        y = mel(bpm, key, mode, bars, R); y *= 10 ** (-20 / 20) / (np.sqrt((y ** 2).mean()) + 1e-9); rid = 'm%04d' % (i + 1); ogg(y, f'{O}/ogg/{rid}.ogg')
        items.append(dict(id=rid, role='mel', bpm=round(bpm, 2), key=NOTES[key], mode=mode, bars=bars, dur=round(len(y) / SR, 3), ch=1, cen=900, rms=-20.0, gain=0, kb=0))
    for i in range(nd):
        bpm = R.choice([140, 145, 150, 160]) + R.uniform(-1, 1); y = drum(bpm, 2, R); y *= 10 ** (-20 / 20) / (np.sqrt((y ** 2).mean()) + 1e-9); rid = 'd%04d' % (i + 1); ogg(y, f'{O}/ogg/{rid}.ogg')
        items.append(dict(id=rid, role='drum', bpm=round(bpm, 2), key=None, mode=None, bars=2, dur=round(len(y) / SR, 3), ch=1, cen=3000, rms=-20.0, gain=0, kb=0))
    json.dump({'v': 1, 'n': len(items), 'items': items}, open(O + '/bank.json', 'w'), separators=(',', ':'))
    with zipfile.ZipFile(O + '/bank.zip', 'w', zipfile.ZIP_DEFLATED) as z:
        z.write(O + '/bank.json', 'bank.json')
        for it in items: z.write(f"{O}/ogg/{it['id']}.ogg", f"ogg/{it['id']}.ogg")
    print('items', len(items), 'zip', os.path.getsize(O + '/bank.zip') // 1024, 'KB')
