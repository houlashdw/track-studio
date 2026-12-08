#!/usr/bin/env python3
"""Сборка app/lib/: мелодические сэмплы VSCO 2 CE (CC0) -> моно OGG + index.json.
Запуск: python3 tools/build_lib.py <папка с клоном sgossner/vsco-2-ce> <app/lib>"""
import sys, os, re, json, subprocess, glob
import numpy as np, soundfile as sf
SRC, OUT = sys.argv[1], sys.argv[2]; os.makedirs(OUT, exist_ok=True)
NN = {'C': 0, 'D': 2, 'E': 4, 'F': 5, 'G': 7, 'A': 9, 'B': 11}
def midi(n):
    m = re.match(r'([A-G])(#?)(\d)', n); return 12 * (int(m.group(3)) + 1) + NN[m.group(1)] + (1 if m.group(2) else 0)
def nm(rx, pos=1): return lambda f: midi(re.search(rx, f).group(pos))
UP = lambda f: 21 + 2 * int(re.search(r'_(\d+)\.wav', f).group(1))
# имя, папка, фильтр, функция корня, длительность с, хвост-затухание с, тег, уровень, петля(с,с) или None, автор, url, примечание
SETS = [
 ('upright', 'Keys/Upright Piano', r'dyn2_rr1', UP, 3.4, .5, 'piano', .55, None, 'Simon Dalzell (Ivy Audio) / Versilian Studios', 'Upright Piano, VSCO 2 CE'),
 ('upright1', 'Keys/Upright Nr1', r'_mf_RR1', nm(r'UR1_([A-G]#?\d)_'), 3.2, .5, 'piano', .55, None, 'Versilian Studios', 'Upright Nr.1, VSCO 2 CE'),
 ('harp', 'Strings/Harp', r'', nm(r'KSHarp_([A-G]#?\d)_'), 3.0, .5, 'string', .6, None, 'Sam Gossner / Versilian Studios', 'Harp, VSCO 2 CE'),
 ('glock', 'Percussion/Glock', r'', nm(r'_([A-G]#?\d)\.wav'), 2.6, .4, 'bell', .5, None, 'Sam Gossner / Versilian Studios', 'Glockenspiel, VSCO 2 CE'),
 ('marimba', 'Percussion/Marimba', r'', nm(r'Outrigger_([A-G]#?\d)_'), 1.7, .25, 'mallet', .55, None, 'Sam Gossner / Versilian Studios', 'Marimba, VSCO 2 CE'),
 ('xylo', 'Percussion/Xylo', r'', nm(r'Medium_([A-G]#?\d)_'), 1.2, .2, 'mallet', .5, None, 'Sam Gossner / Versilian Studios', 'Xylophone, VSCO 2 CE'),
 ('violins', 'Strings/Violin Section/susVib', r'_v1\.', nm(r'susVib_([A-G]#?\d)_'), 4.6, .5, 'strsus', .5, (1.6, 3.9), 'Sam Gossner / Versilian Studios', 'Violin section, sustained vibrato, VSCO 2 CE'),
 ('cellos', 'Strings/Cello Section/susvib', r'_v1_1\.', nm(r'susvib_([A-G]#?\d)_'), 4.6, .5, 'strsus', .55, (1.6, 3.9), 'Sam Gossner / Versilian Studios', 'Cello section, sustained vibrato, VSCO 2 CE'),
 ('horn', 'Brass/F Horn/sus', r'_v2_1\.', nm(r'sus_([A-G]#?\d)_'), 4.4, .5, 'brasssus', .5, (1.4, 3.7), 'Sam Gossner / Versilian Studios', 'French horn, sustained, VSCO 2 CE'),
 ('trumpet', 'Brass/Trumpet/stac', r'_v2_rr1', nm(r'stac_([A-G]#?\d)_'), 1.0, .15, 'brass', .5, None, 'Sam Gossner / Versilian Studios', 'Trumpet staccato, VSCO 2 CE'),
 ('bassp', 'Strings/Solo Contrabass/Pizz', r'_v1_rr1', nm(r'Pizz_([A-G]#?\d)_'), 1.5, .25, 'bass', .6, None, 'Sam Gossner / Versilian Studios', 'Solo contrabass, pizzicato, VSCO 2 CE'),
 ('uprightf', 'Keys/Upright Piano', r'dyn3_rr1', UP, 3.0, .5, 'piano', .5, None, 'Simon Dalzell (Ivy Audio) / Versilian Studios', 'Upright Piano, forte, VSCO 2 CE'),
 ('violinpz', 'Strings/Solo Violin/Pizz', r'_f_RR1', nm(r'Pizz_([A-G]#?\d)_'), 1.3, .25, 'string', .6, None, 'Sam Gossner / Versilian Studios', 'Solo violin, pizzicato, VSCO 2 CE'),
 ('cellopz', 'Strings/Cello Section/pizzT', r'_v2_RR1', nm(r'pizzT_([A-G]#?\d)_'), 1.4, .25, 'string', .6, None, 'Sam Gossner / Versilian Studios', 'Cello section, pizzicato, VSCO 2 CE'),
]
idx = {'_license': 'VSCO 2 CE (Versilian Studios Chamber Orchestra: Community Edition), CC0 1.0', '_url': 'https://github.com/sgossner/VSCO-2-CE', 'inst': {}}
tot = 0
for name, d, flt, rootf, dur, rel, tag, lv, loop, author, descr in SETS:
    files = sorted(f for f in glob.glob(os.path.join(SRC, d, '*.wav')) if re.search(flt, f)) if flt else sorted(glob.glob(os.path.join(SRC, d, '*.wav')))
    zones = []
    for f in files:
        try: root = rootf(os.path.basename(f)) + (12 if name in ('glock', 'marimba', 'xylo', 'violins', 'cellos', 'horn', 'trumpet', 'bassp', 'cellopz') else 0)   # в именах VSCO C3 = 60: сверено по высоте (yin)
        except Exception: continue
        x, sr = sf.read(f); x = x.mean(1) if x.ndim > 1 else x
        nz = np.where(np.abs(x) > 10 ** (-48 / 20) * np.abs(x).max())[0]; x = x[nz[0]:] if len(nz) else x   # срезаем тишину в начале
        n = int(dur * sr); x = x[:n]
        r = int(rel * sr); x[-r:] *= np.linspace(1, 0, min(r, len(x)))[-len(x[-r:]):] ** 2 if len(x) >= r else 1
        a = x[:int(.4 * sr)]; rms = np.sqrt((a ** 2).mean()) + 1e-9; x = x * (0.09 / rms)   # выравниваем по громкости атаки
        pk = np.abs(x).max()
        if pk > .95: x = x * (.95 / pk)
        base = f'{name}_{root}'; wav = f'/tmp/_lib_{base}.wav'; sf.write(wav, x.astype(np.float32), sr)
        subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', wav, '-ac', '1', '-ar', '32000' if tag in ('strsus', 'brasssus', 'bass') else '44100', '-c:a', 'libvorbis', '-q:a', '3', f'{OUT}/{base}.ogg'], check=True); os.remove(wav)
        z = {'f': base + '.ogg', 'root': root, 'len': round(len(x) / sr, 2)}; zones.append(z); tot += os.path.getsize(f'{OUT}/{base}.ogg')
    zones.sort(key=lambda z: z['root'])
    ent = {'tag': tag, 'lv': lv, 'author': author, 'license': 'CC0 1.0', 'url': 'https://github.com/sgossner/VSCO-2-CE/tree/master/' + d.replace(' ', '%20'), 'descr': descr, 'zones': zones}
    if loop: ent['loop'] = list(loop)
    idx['inst'][name] = ent; print(name, len(zones), 'zones')
json.dump(idx, open(f'{OUT}/index.json', 'w'), ensure_ascii=False, indent=0)
print('total MB', round(tot / 1048576, 2))
