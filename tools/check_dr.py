#!/usr/bin/env python3
"""Проверка app/lib/dr (ударные) и app/lib/dr2 (FreePats-мультисэмплы), собранных tools/build_dr.py.
Запуск: python3 tools/check_dr.py [--root <корень репо>]   (код выхода 1, если есть нарушения)
dr: файлы из index.json существуют и декодируются, нет «сирот», пик <= 0.98, RMS > -50 дБ, длительности в лимитах роли, хвост без щелчка (последние 5 мс),
    нет дублей по хэшу аудио, суммарный размер <= 14 МБ, файлов <= 260; печатает распределение центроидов по ролям и статистику отсева.
dr2: зоны существуют/декодируются, пик <= 0.98, размер <= 12 МБ, для sustain-инструментов (loop) длина >= loop[1]+0.3 с и стабильность уровня тела (петля без провалов),
    корень зоны ~ реальная высота (автокорреляция, допуск 0.7 полутона по модулю октавы; расхождения печатаются как предупреждения)."""
import sys, os, json, hashlib, glob
import numpy as np, soundfile as sf
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
if '--root' in sys.argv: ROOT = sys.argv[sys.argv.index('--root') + 1]
DR = os.path.join(ROOT, 'app', 'lib', 'dr'); DR2 = os.path.join(ROOT, 'app', 'lib', 'dr2')
LIM = {'kick': .9, 'snare': .7, 'clap': .7, 'hat': .25, 'ohat': .9, 'perc': .6, 'crash': .9}
bad = []; warn = []
def fail(m): bad.append(m); print('  [НАРУШЕНИЕ]', m)
def read(p):
    x, sr = sf.read(p, dtype='float64', always_2d=True); return x.mean(1), sr
def du(d): return sum(os.path.getsize(f) for f in glob.glob(d + '/*'))

# ------------------------------------------------------------ dr
print('== dr (ударные)'); ix = json.load(open(DR + '/index.json')); n = 0; seen = {}; files = set()
print(f"{'роль':6} {'файлов':>6} {'КБ':>6}  центроид Гц (мин / p25 / мед / p75 / макс)   dc мс мед   packs")
for role in LIM:
    its = ix.get(role, []); cts = []; kb = 0; packs = {}
    for it in its:
        p = os.path.join(DR, it['f']); files.add(it['f'])
        if not os.path.exists(p): fail('нет файла ' + it['f']); continue
        try: x, sr = read(p)
        except Exception as e: fail(f"не декодируется {it['f']}: {e}"); continue
        n += 1; kb += os.path.getsize(p) / 1024; packs[it['pack']] = packs.get(it['pack'], 0) + 1
        pk = np.abs(x).max()
        if pk > .98: fail(f"{it['f']}: пик {pk:.3f} > 0.98 (клиппинг)")
        rms = 20 * np.log10(np.sqrt(np.mean(x ** 2)) + 1e-12)
        if rms < -50: fail(f"{it['f']}: RMS {rms:.1f} дБ — тишина")
        if len(x) / sr > LIM[role] + .03: fail(f"{it['f']}: длительность {len(x) / sr:.3f} с > {LIM[role]} с")
        tail = np.abs(x[-int(.005 * sr):]).max() / (pk + 1e-12)
        if tail > .25: warn.append(f"{it['f']}: конец файла не затухает ({tail:.2f} от пика) — возможен щелчок")
        if sr != 44100: fail(f"{it['f']}: sr {sr}")
        h = hashlib.sha1(np.round(x[:8000] * 1000).astype(np.int16).tobytes()).hexdigest()
        if h in seen: fail(f"дубль аудио: {it['f']} == {seen[h]}")
        seen[h] = it['f']; cts.append(it['ct'])
        for k in ('f', 'src', 'pack', 'lic', 'len', 'pk', 'rm', 'dc', 'ct', 'lo', 'br', 'tn', 'bz', 'g'):
            if k not in it: fail(f"{it['f']}: нет поля {k}")
    q = np.percentile(cts, [0, 25, 50, 75, 100]).astype(int) if cts else [0] * 5
    dcm = int(np.median([i['dc'] for i in its])) if its else 0
    print(f"{role:6} {len(its):6d} {kb:6.0f}  {q[0]:6d} / {q[1]:6d} / {q[2]:6d} / {q[3]:6d} / {q[4]:6d}        {dcm:5d}   {packs}")
orph = [f for f in os.listdir(DR) if f.endswith('.ogg') and f not in files]
if orph: fail('файлы вне index.json: ' + ', '.join(orph[:5]))
mb = du(DR) / 1048576; print(f'всего файлов {n}, размер dr/ {mb:.2f} МБ')
if n > 260: fail(f'файлов {n} > 260')
if mb > 14: fail(f'размер dr/ {mb:.1f} МБ > 14')
print('отсев по ролям (кандидатов -> оставлено; причины):'); tot_c = tot_k = 0
for role, v in ix.get('_stats', {}).items():
    tot_c += v['candidates']; tot_k += v['kept']
    print(f"  {role}: {v['candidates']} -> {v['kept']};", '; '.join(f'{k}: {c}' for k, c in v['rejected'].items()) or 'без отсева')
print(f'  итого кандидатов {tot_c}, оставлено {tot_k}, отсеяно {tot_c - tot_k}')

# ------------------------------------------------------------ dr2
print('\n== dr2 (FreePats, мультисэмплы)'); ix2 = json.load(open(DR2 + '/index.json')); n2 = 0; files2 = set()
def f0_of(x, sr, m):
    nom = 440 * 2 ** ((m - 69) / 12); lo = int(sr / (nom * 2 ** (1.0))); hi = int(sr / (nom / 2 ** 1.0)); o = int(.3 * sr); y = x[o:o + 8192]
    if len(y) < 4096 or np.abs(y).max() < 1e-4: return None
    y = y - y.mean(); ac = np.correlate(y, y, 'full')[len(y) - 1:]; ac /= ac[0] + 1e-12; hi = min(hi, len(ac) - 2); lo = max(lo, 20)
    if hi <= lo: return None
    j = lo + int(np.argmax(ac[lo:hi])); a, b, c = ac[j - 1], ac[j], ac[j + 1]; d = a - 2 * b + c; j = j + (.5 * (a - c) / d if d else 0)
    return sr / j
for name, e in ix2['inst'].items():
    zs = e['zones']; loop = e.get('loop'); sust = []; offs = []
    for z in zs:
        p = os.path.join(DR2, z['f']); files2.add(z['f'])
        if not os.path.exists(p): fail('нет файла ' + z['f']); continue
        try: x, sr = read(p)
        except Exception as ex: fail(f"не декодируется {z['f']}: {ex}"); continue
        n2 += 1
        if np.abs(x).max() > .98: fail(f"{z['f']}: пик > 0.98")
        if abs(len(x) / sr - z['len']) > .05: fail(f"{z['f']}: len в индексе {z['len']} != {len(x) / sr:.2f}")
        if loop:
            if len(x) / sr < loop[1] + .3: fail(f"{z['f']}: короче петли")
            else:
                w = int(.25 * sr); r = [np.sqrt(np.mean(x[int(t * sr):int(t * sr) + w] ** 2)) for t in np.arange(loop[0], loop[1] - .25, .25)]
                sust.append(max(r) / (min(r) + 1e-9))
        f0 = f0_of(x, sr, z['root'])
        if f0:
            cents = 1200 * np.log2(f0 / (440 * 2 ** ((z['root'] - 69) / 12))); cm = ((cents + 600) % 1200) - 600
            offs.append(abs(cm))
            if abs(cm) > 70 and name not in ('swp',): warn.append(f"{z['f']}: высота по автокорреляции отличается от root на {cm:.0f} цент (по модулю октавы)")
    mbi = sum(os.path.getsize(os.path.join(DR2, z['f'])) for z in zs if os.path.exists(os.path.join(DR2, z['f']))) / 1048576
    print(f"{name:5} зон {len(zs):3d} корни {zs[0]['root']}..{zs[-1]['root']} {mbi:5.2f} МБ" + (f"  петля {loop}, перепад уровня тела макс/мин мед {np.median(sust):.2f} (макс {max(sust):.2f})" if sust else '  без петли (плак)') + (f"  высота: |откл.| мед {np.median(offs):.0f} цент" if offs else ''))
    if sust and max(sust) > 2.5: warn.append(f'{name}: перепад уровня тела петли до {max(sust):.1f}× — возможна «дышащая» петля')
orph2 = [f for f in os.listdir(DR2) if f.endswith('.ogg') and f not in files2]
if orph2: fail('dr2: файлы вне index.json: ' + ', '.join(orph2[:5]))
mb2 = du(DR2) / 1048576; print(f'всего зон {n2}, размер dr2/ {mb2:.2f} МБ')
if mb2 > 12: fail(f'размер dr2/ {mb2:.1f} МБ > 12')
if warn:
    print('\nпредупреждения (%d):' % len(warn))
    for w in warn[:25]: print('  -', w)
print('\nИТОГ:', 'OK' if not bad else f'{len(bad)} нарушений'); sys.exit(1 if bad else 0)
