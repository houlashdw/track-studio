#!/usr/bin/env python3
"""v15: дописывает в app/lib/ настоящие сэмплы гитар/клавиш/баса (FreePats CC0, Greg Sullivan CC-BY 3.0) -> моно OGG + записи в index.json.
Запуск: python3 tools/build_lib2.py <папка с клонами: egc egd bas ngt epi> <app/lib>
Клоны (git clone, затем checkout): freepats/electric-guitar-FSBS-clean 192cf0d -> egc, ...-dist2 21261b8 -> egd, electric-bass-YR 8dcb7ea -> bas,
spanish-classical-guitar 6f4eb1b -> ngt, sfzinstruments/GregSullivan.E-Pianos 8c3e581 -> epi.
Зоны: поле vl — центр слоя velocity (0..1), rr — номер round-robin; движок (pickZone) берёт слой по velocity и rr по хэшу ноты."""
import sys, os, re, json, subprocess, glob
from fractions import Fraction
import numpy as np, soundfile as sf
from scipy.signal import resample_poly
SRC, OUT = sys.argv[1], sys.argv[2]; os.makedirs(OUT, exist_ok=True)
NN = {'C': 0, 'D': 2, 'E': 4, 'F': 5, 'G': 7, 'A': 9, 'B': 11}

def sfz_regions(path, defs=None):
    """минимальный разбор SFZ: <global>/<group>/<region>, наследование opcode, #define, default_path"""
    defs = dict(defs or {}); txt = open(path, encoding='utf-8', errors='replace').read()
    txt = re.sub(r'//[^\n]*', '', txt)
    for m in re.finditer(r'#define\s+(\$\w+)\s+(\S+)', txt): defs[m.group(1)] = m.group(2)
    txt = re.sub(r'#define[^\n]*', '', txt)
    for k, v in sorted(defs.items(), key=lambda kv: -len(kv[0])): txt = txt.replace(k, v)
    dp = ''; cur = {'global': {}, 'group': {}}; out = []
    for hdr, body in re.findall(r'<(\w+)>([^<]*)', txt):
        ops = dict(re.findall(r'(\w+)=(.*?)(?=\s+\w+=|\s*$)', body.strip(), re.S))
        if hdr == 'control': dp = ops.get('default_path', '')
        elif hdr == 'global': cur['global'] = ops
        elif hdr == 'group': cur['group'] = ops
        elif hdr == 'region':
            r = dict(cur['global']); r.update(cur['group']); r.update(ops); r['_dp'] = dp; out.append(r)
    return out

def midi_of(n):
    m = re.match(r'([A-Ga-g])([#b]?)(-?\d)', n); b = NN[m.group(1).upper()] + {'#': 1, 'b': -1, '': 0}[m.group(2)]; return 12 * (int(m.group(3)) + 1) + b

def thin(roots, minsp):
    ks = sorted(set(roots)); keep = [ks[0]]
    for r in ks[1:-1]:
        if r - keep[-1] >= minsp: keep.append(r)
    if len(ks) > 1: keep.append(ks[-1])
    return set(keep)

def encode(x, sr_in, sr_out, dst, q=3):
    wav = '/tmp/_lib2.wav'; sf.write(wav, x.astype(np.float32), sr_out)
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', wav, '-ac', '1', '-ar', str(sr_out), '-c:a', 'libvorbis', '-q:a', str(q), dst], check=True); os.remove(wav)

def build(name, regions, base, dur, rel, sr_out, tag, lv, author, lic, url, descr, minsp=1, rrmax=None, q=3, gdb=0, tgt=0.09, trim_first=True):
    """regions: [{file, root, vl, rr, tune, vol}] -> зоны"""
    # отбор корней по каждому слою отдельно (у слоёв Wurlitzer разные корни)
    layers = sorted(set(r['vl'] for r in regions)); keep = []
    for L in layers:
        rs = [r for r in regions if r['vl'] == L]; kept = thin([r['root'] for r in rs], minsp)
        keep += [r for r in rs if r['root'] in kept and r['rr'] < (rrmax or {}).get(round(L, 2), 99)]
    zones = []; tot = 0
    for r in keep:
        x, sr = sf.read(r['file']); x = x.mean(1) if x.ndim > 1 else x
        if r.get('tune'):
            f = Fraction(2 ** (r['tune'] / 1200.0)).limit_denominator(4000); x = resample_poly(x, f.denominator, f.numerator)   # tune>0: воспроизведение выше -> сэмпл читаем быстрее
        if r.get('vol'): x = x * 10 ** (r['vol'] / 20)
        nz = np.where(np.abs(x) > 10 ** (-48 / 20) * np.abs(x).max())[0]; x = x[nz[0]:] if len(nz) else x
        n = int(dur * sr); x = x[:n].copy(); k = int(rel * sr)
        if len(x) > k: x[-k:] *= np.linspace(1, 0, k) ** 2
        a = x[:int(.4 * sr)]; rms = np.sqrt((a ** 2).mean()) + 1e-9; x = x * (tgt * (.75 + .35 * r['vl']) / rms) * 10 ** (gdb / 20)
        pk = np.abs(x).max()
        if pk > .95: x = x * (.95 / pk)
        fn = f"{base}_{r['root']}_{int(round(r['vl'] * 100)):02d}_{r['rr']}.ogg"
        if sr != sr_out: x = resample_poly(x, sr_out, sr)
        encode(x, sr_out, sr_out, f'{OUT}/{fn}', q)
        zones.append({'f': fn, 'root': r['root'], 'len': round(len(x) / sr_out, 2), 'vl': round(r['vl'], 2), 'rr': r['rr']}); tot += os.path.getsize(f'{OUT}/{fn}')
    zones.sort(key=lambda z: (z['root'], z['vl'], z['rr']))
    roots = sorted(set(z['root'] for z in zones)); gap = max(b - a for a, b in zip(roots, roots[1:]))
    print(f'{name}: {len(zones)} файлов, {len(roots)} корней, слоёв {len(layers)}, макс. шаг {gap} пт, {tot / 1048576:.2f} МБ')
    ent = {'tag': tag, 'lv': lv, 'author': author, 'license': lic, 'url': url, 'descr': descr, 'zones': zones}
    return ent, tot

def guitar(d, sfz, flt_rr=None):
    out = []; seen = {}
    for r in sfz_regions(f'{SRC}/{d}/{sfz}'):
        s = r['sample']; fn = f"{SRC}/{d}/{r['_dp']}{s}"
        if '/small/' in s: continue
        root = int(r.get('pitch_keycenter') or r['key'])
        hv = int(r.get('hivel', 127)); lvv = int(r.get('lovel', 0)); vl = (lvv + hv) / 2 / 127 if ('hivel' in r or 'lovel' in r) else .87   # без слоёв velocity (верхние струны) — считаем «жёстким»
        key = (root, round(vl, 2)); rr = seen.get(key, 0); seen[key] = rr + 1
        out.append({'file': fn, 'root': root, 'vl': vl, 'rr': rr})
    return out

idx = json.load(open(f'{OUT}/index.json')); total = 0
GB = 'FreePats project (freepats.zenvoid.org)'
NEW = {}
# --- электрогитара чистая / с перегрузом (Fender, прямой вход + ампл/рэк): CC0, обрезаем до плака 2,5 с / 3 с
NEW['egc'] = build('egc', guitar('egc', 'EGuitarFSBS-clean bridge 20260807.sfz'), 'egc', 2.5, .6, 44100, 'gtr', .9, GB + ' / Electric Guitar FSBS (clean)', 'CC0 1.0',
                   'https://github.com/freepats/electric-guitar-FSBS-clean', 'Electric Guitar FSBS clean, bridge pickup (commit 192cf0d)', rrmax={0.36: 1, 0.87: 2})
NEW['egd'] = build('egd', guitar('egd', 'EGuitarFSBS-dist2 bridge 20220911.sfz'), 'egd', 3.0, .7, 44100, 'gtr', .8, GB + ' / Electric Guitar FSBS (dist2)', 'CC0 1.0',
                   'https://github.com/freepats/electric-guitar-FSBS-dist2', 'Electric Guitar FSBS dist2, bridge pickup (commit 21261b8)', rrmax={0.36: 1, 0.87: 2}, q=3)
# --- нейлон
ng = []
for r in sfz_regions(f'{SRC}/ngt/SpanishClassicalGuitar-20190618.sfz'):
    ng.append({'file': f"{SRC}/ngt/{r['sample']}", 'root': int(r['pitch_keycenter']) if 'pitch_keycenter' in r else int(r['key']), 'vl': .7, 'rr': 0})
NEW['ngt'] = build('ngt', ng, 'ngt', 2.5, .6, 44100, 'gtr', .9, 'Roberto Gerard (FreePats)', 'CC0 1.0', 'https://github.com/freepats/spanish-classical-guitar', 'Spanish classical guitar (commit 6f4eb1b)')
# --- бас: пальцы / медиатор
for nm, sfzn, sub in (('bsf', 'FingerBassYR 20190930.sfz', 'finger'), ('bsp', 'PickedBassYR 20190930.sfz', 'pick')):
    bb = []
    for r in sfz_regions(f'{SRC}/bas/{sfzn}'):
        root = int(r['pitch_keycenter']) if 'pitch_keycenter' in r else int(r['key']); bb.append({'file': f"{SRC}/bas/{r['sample']}", 'root': root, 'vl': .7, 'rr': 0})
    NEW[nm] = build(nm, bb, nm, 3.0, .5, 32000, 'bass', .8, 'Andrea Biasior (Yamaha RBX), FreePats', 'CC0 1.0', 'https://github.com/freepats/electric-bass-YR', f'Electric bass YR, {"fingers" if sub == "finger" else "pick"} (commit 8dcb7ea)', minsp=1)
# --- электропиано Greg Sullivan (CC-BY 3.0)
GS = 'Greg Sullivan (sullivang.net), SFZ: kinwie'
w = []
for r in sfz_regions(f'{SRC}/epi/Wurlitzer EP200/Wurlitzer EP200.sfz', {'$EXT': 'flac'}):
    lo, hi = int(r.get('lovel', 0)), int(r.get('hivel', 127)); fn = f"{SRC}/epi/Wurlitzer EP200/Samples/{r['sample']}"
    if os.path.exists(fn): w.append({'file': fn, 'root': int(r['pitch_keycenter']), 'vl': (lo + hi) / 2 / 127, 'rr': 0, 'tune': float(r.get('tune', 0)), 'vol': float(r.get('volume', 0))})
# один файл на (файл, корень, слой): регионы одного сэмпла на разных клавишах дают дубли
def uniq(L):
    s = set(); o = []
    for r in L:
        k = (r['file'], r['root'], round(r['vl'], 2))
        if k not in s: s.add(k); o.append(r)
    return o
w = [r for r in uniq(w) if .3 < r['vl'] < .95 or True]
NEW['wurli'] = build('wurli', w, 'wurli', 3.0, .6, 44100, 'ep', .9, GS + ' / Wurlitzer EP200', 'CC-BY 3.0', 'https://github.com/sfzinstruments/GregSullivan.E-Pianos', 'Wurlitzer EP200 (commit 8c3e581)', minsp=1)
pn = []
for r in sfz_regions(f'{SRC}/epi/Pianet T/Pianet T.sfz', {'$EXT': 'flac'}):
    lo, hi = int(r.get('lovel', 0)), int(r.get('hivel', 127)); s = r['sample']
    if 'release' in s: continue
    fn = f"{SRC}/epi/Pianet T/Samples/{s}"
    if os.path.exists(fn): pn.append({'file': fn, 'root': int(r['pitch_keycenter']), 'vl': (lo + hi) / 2 / 127, 'rr': 0, 'tune': float(r.get('tune', 0)), 'vol': float(r.get('volume', 0))})
NEW['pianet'] = build('pianet', uniq(pn), 'pianet', 2.8, .5, 44100, 'ep', .9, GS + ' / Hohner Pianet T', 'CC-BY 3.0', 'https://github.com/sfzinstruments/GregSullivan.E-Pianos', 'Hohner Pianet T (commit 8c3e581)', minsp=1)
cp = []
for r in sfz_regions(f'{SRC}/epi/CP80/CP80.sfz', {'$EXT': 'flac'}):
    lo, hi = int(r.get('lovel', 0)), int(r.get('hivel', 127)); s = r['sample']
    if 'release' in s.lower(): continue
    fn = f"{SRC}/epi/CP80/Samples/{s}"
    if os.path.exists(fn): cp.append({'file': fn, 'root': int(r['pitch_keycenter']), 'vl': (lo + hi) / 2 / 127, 'rr': 0, 'tune': float(r.get('tune', 0)), 'vol': float(r.get('volume', 0))})
NEW['cp80'] = build('cp80', uniq(cp), 'cp80', 3.0, .6, 44100, 'ep', .9, GS + ' / Yamaha CP80', 'CC-BY 3.0', 'https://github.com/sfzinstruments/GregSullivan.E-Pianos', 'Yamaha CP80 electric grand (commit 8c3e581)', minsp=1)
for k, (ent, tot) in NEW.items(): idx['inst'][k] = ent; total += tot
json.dump(idx, open(f'{OUT}/index.json', 'w'), ensure_ascii=False, indent=0)
print('новых файлов МБ:', round(total / 1048576, 2))
