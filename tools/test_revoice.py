#!/usr/bin/env python3
"""Тест revoice (v34): python3 tools/test_revoice.py [OUT] [--bank /tmp/bank_ru] [--vocals REAL.mp3]
 1) синтетический «вокал» (гармонический тон с известными нотами G-минора, вибрато, паузы): analyze находит ноты (>=80 %, высота <=50 цент);
 2) build: нет NaN, p95 f0 <= 440 Гц, нота -> новая высота (медиана ошибки <= 30 цент относительно оригинала-12), в ладу >= 90 %;
 3) детерминизм: одинаковый seed = побитово то же, разные seed = разные юниты/звук;
 4) (--vocals) реальный вокал: метрики по порогам. Нужен банк юнитов (/tmp/bank_ru) — иначе юнит-тесты пропускаются. Код 0 = всё OK."""
import sys, os, json, hashlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, soundfile as sf
import revoice as RV
OUT = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith('--') else '/dev/shm/test_revoice'
BANK = sys.argv[sys.argv.index('--bank') + 1] if '--bank' in sys.argv else '/tmp/bank_ru'
REAL = sys.argv[sys.argv.index('--vocals') + 1] if '--vocals' in sys.argv else None
os.makedirs(OUT, exist_ok=True); fails = []
def check(n, ok, info=''):
    print(('OK   ' if ok else 'FAIL ') + n + ('  ' + str(info) if info != '' else ''), flush=True)
    if not ok: fails.append(n)

def synth(path, notes, sr=22050):
    """notes: [(midi, t0, dur)]; гармонический «голос» с вибрато 5,5 Гц ±20 цент и формантной огибающей"""
    n = int((notes[-1][1] + notes[-1][2] + .5) * sr); y = np.zeros(n); t = np.arange(n) / sr
    for m, t0, d in notes:
        a, b = int(t0 * sr), int((t0 + d) * sr); tt = t[a:b] - t0; f = 440 * 2 ** ((m - 69 + .2 * np.sin(2 * np.pi * 5.5 * tt) / 1.) / 12); ph = 2 * np.pi * np.cumsum(f) / sr
        env = np.minimum(1, tt / .03) * np.minimum(1, (d - tt) / .05); y[a:b] += env * sum(np.sin(k * ph) / k ** 1.1 * (1 if k * 440 < 3500 else .1) for k in range(1, 12))
    sf.write(path, (y / np.abs(y).max() * .6).astype(np.float32), sr)
    return notes

# 1) analyze на синтетике (G минор: G4 A4 Bb4 C5 D5 ...)
notes = [(67, .5, .5), (70, 1.1, .4), (72, 1.6, .6), (74, 2.4, .5), (70, 3.0, .7), (67, 3.9, .6), (69, 4.6, .4), (65, 5.1, .8)]
sp = os.path.join(OUT, 'syn.wav'); synth(sp, notes); A = RV.analyze(sp, 99.27, 0.0, 7, log=lambda *a: None)
got = [x['midi'] for x in A['notes']]; hit = 0
for m, t0, d in notes:
    c = [x for x in A['notes'] if abs(x['t0'] - t0) < .12 and abs(x['midi'] - m) < .5]; hit += bool(c)
check('analyze: ноты найдены', hit >= .8 * len(notes), '%d/%d (найдено %d)' % (hit, len(notes), len(A['notes'])))
check('analyze: сетка/статистика', 'grid_err_med_ms' in A['stats'] and A['stats']['in_scale_orig'] >= .9, A['stats']['in_scale_orig'])
# 2-3) build (нужны юниты)
if not os.path.exists(os.path.join(BANK, 'manifest.json')):
    print('SKIP юниты: нет банка', BANK)
else:
    up = os.path.join(OUT, 'units_small.npz'); U0 = RV.build_units(BANK, up, log=lambda *a: None, limit=14); U = RV.load_units(up)
    check('units: есть гласные a/o/e', {'a', 'o'} <= {u['v'] for u in U}, len(U))
    w1, i1 = RV.build(A, U, seed=1); w1b, _ = RV.build(A, U, seed=1); w2, i2 = RV.build(A, U, seed=2)
    h = lambda w: hashlib.md5(np.round(w * 32767).astype(np.int16).tobytes()).hexdigest()
    check('детерминизм: seed 1 = seed 1', h(w1) == h(w1b)); check('разные seed = разный звук', h(w1) != h(w2))
    check('нет NaN/inf', bool(np.isfinite(w1).all()))
    m = RV.metrics(A, w1, reg=-12)
    check('p95 f0 <= 440 Гц', m['p95_f0_ok'], m['f0_hz_p5_50_95']); check('ноты: ошибка высоты <= 30 цент (медиана)', m.get('note_med_abs_cents', 999) <= 30, m.get('note_med_abs_cents'))
    check('в ладу >= 90 %', m['in_scale_new'] >= .9, m['in_scale_new']); check('длительность = оригинал', abs(m['dur_ratio'] - 1) < .03, m['dur_ratio'])
    wq, iq = RV.build(A, U, seed=1, quant=.6); check('quant: ошибка сетки не растёт', iq['grid_err_med_abs_ms'] <= i1['grid_err_med_abs_ms'] + .5, (i1['grid_err_med_abs_ms'], iq['grid_err_med_abs_ms']))
    if REAL:
        Ar = RV.analyze(REAL); full = os.path.join(OUT, 'units_full.npz'); Ur = RV.load_units(full) if os.path.exists(full) else U
        wr, _ = RV.build(Ar, Ur, seed=1); wr, _ = RV.postclean(wr); mr = RV.metrics(Ar, wr, reg=-12); print(json.dumps(mr))
        check('real: p95 <= 440, ошибка кадров <= 30 цент, в ладу >= 85 %, NaN 0', mr['p95_f0_ok'] and mr['frame_med_abs_cents'] <= 30 and mr['in_scale_new'] >= .85 and mr['nan'] == 0)
print('\nИТОГ:', 'всё OK' if not fails else 'FAIL: ' + ', '.join(fails)); sys.exit(1 if fails else 0)
