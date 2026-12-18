#!/usr/bin/env python3
"""Собственные «чип»-звуки (8-bit): прямоугольник/пульс/треугольник/шум, детерминированно, наш код -> CC0.
gen() -> [{'id','role','tags','kind','x','sr','hz'}] ; grow.py кодирует их как любые другие звуки."""
import numpy as np
SR = 44100

def _env(n, a=.002, d=.12, s=.55, r=.06, hold=None):
    t = np.arange(n) / SR; e = np.ones(n)
    e = np.where(t < a, t / a, 1.0)
    dd = np.clip((t - a) / max(d, 1e-3), 0, 1); e = e * (1 - (1 - s) * dd)
    tail = int(r * SR); e[-tail:] *= np.linspace(1, 0, tail) if tail < n else 1
    return e

def pulse(f, n, duty):
    ph = (np.arange(n) * f / SR) % 1.0; return np.where(ph < duty, 1.0, -1.0)

def tri(f, n):
    ph = (np.arange(n) * f / SR) % 1.0; return 4 * np.abs(ph - .5) - 1

def noise(n, seed, hold=1):
    r = np.random.RandomState(seed); v = r.uniform(-1, 1, n // hold + 1); return np.repeat(v, hold)[:n]

def lfsr(n, seed, short=False, period=8):
    r = np.random.RandomState(seed); v = r.choice([-1.0, 1.0], size=n // period + 2) if not short else np.tile(r.choice([-1.0, 1.0], 31), n // period // 31 + 2)
    return np.repeat(v, period)[:n]

def gen():
    out = []; mid = lambda m: 440.0 * 2 ** ((m - 69) / 12)
    for duty, nm in ((.125, 'pulse12'), (.25, 'pulse25'), (.5, 'square')):
        for m in (45, 52, 57, 64, 69, 76):
            n = int(.9 * SR); x = pulse(mid(m), n, duty) * _env(n, .002, .15, .5, .08)
            out.append(dict(id=f'chip_{nm}_{m}', role='inst', kind='note', tags=['chiptune', '8bit', 'square lead' if duty == .5 else 'pulse lead'], x=x * .5, sr=SR, hz=m))
    for m in (28, 33, 36, 40, 45, 48):
        n = int(.8 * SR); x = tri(mid(m), n) * _env(n, .002, .3, .75, .06)
        out.append(dict(id=f'chip_tri_{m}', role='bass', kind='note', tags=['chiptune', '8bit', 'triangle bass'], x=x * .7, sr=SR, hz=m))
    for m in (60, 67, 72):
        n = int(1.8 * SR); t = np.arange(n) / SR; vib = 1 + .006 * np.sin(2 * np.pi * 5.5 * t) * np.clip(t * 4, 0, 1)
        x = pulse(mid(m) * vib, n, .25) * _env(n, .004, .4, .7, .2)
        out.append(dict(id=f'chip_pad_{m}', role='pad', kind='note', tags=['chiptune', '8bit'], x=x * .35, sr=SR, hz=m))
    # ударные: ядро-шум + пинг питча
    for k, (f0, f1, ln) in enumerate(((150, 45, .28), (200, 55, .22), (120, 40, .36))):
        n = int(ln * SR); t = np.arange(n) / SR; f = f1 + (f0 - f1) * np.exp(-t * 28); ph = np.cumsum(f) / SR
        x = np.sign(np.sin(2 * np.pi * ph)) * np.exp(-t * 11) * .8 + tri(1, n) * 0
        out.append(dict(id=f'chip_kick_{k}', role='kick', kind='hit', tags=['chiptune', '8bit'], x=x, sr=SR))
    for k, (hold, dec, tone) in enumerate(((2, 22, 190), (3, 16, 160), (1, 30, 230))):
        n = int(.2 * SR); t = np.arange(n) / SR
        x = lfsr(n, 11 + k, False, hold * 4) * np.exp(-t * dec) * .7 + pulse(tone, n, .5) * np.exp(-t * 60) * .3
        out.append(dict(id=f'chip_snare_{k}', role='snare', kind='hit', tags=['chiptune', '8bit'], x=x, sr=SR))
    for k, (hold, dec) in enumerate(((1, 70), (1, 55), (2, 85))):
        n = int(.09 * SR); t = np.arange(n) / SR
        out.append(dict(id=f'chip_hat_{k}', role='hat', kind='hit', tags=['chiptune', '8bit'], x=noise(n, 31 + k, hold) * np.exp(-t * dec) * .7, sr=SR))
    n = int(.55 * SR); t = np.arange(n) / SR
    out.append(dict(id='chip_ohat_0', role='ohat', kind='hit', tags=['chiptune', '8bit'], x=noise(n, 41, 1) * np.exp(-t * 9) * .6, sr=SR))
    n = int(.5 * SR); t = np.arange(n) / SR; f = 900 * np.exp(-t * 3.2); ph = np.cumsum(f) / SR
    out.append(dict(id='chip_laser', role='fx', kind='hit', tags=['chiptune', '8bit', 'laser'], x=np.sign(np.sin(2 * np.pi * ph)) * np.exp(-t * 5) * .5, sr=SR))
    n = int(.4 * SR); t = np.arange(n) / SR; f = 400 + 900 * np.minimum(t / .08, 1) ** 1.0 * (t < .16); ph = np.cumsum(f) / SR
    out.append(dict(id='chip_coin', role='fx', kind='hit', tags=['chiptune', '8bit', 'coin'], x=pulse(1, n, .5) * 0 + np.sign(np.sin(2 * np.pi * ph)) * np.exp(-t * 7) * .5, sr=SR))
    return out
