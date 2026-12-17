#!/usr/bin/env python3
"""Сборка новых сэмплов (все CC0): app/lib/dr/ — электронные ударные (Stargate sample pack + LMMS assets), app/lib/dr2/ — синтез-мультисэмплы FreePats.
Движок их пока не читает (инертны); индексы в формате app/smp/index.json (dr) и app/lib/index.json (dr2).

Воспроизводимо:  python3 tools/build_dr.py --fetch /tmp/srcs     # клоны по закреплённым коммитам (git init + fetch --depth 1 <sha>)
                 python3 tools/build_dr.py --build /tmp/srcs     # -> app/lib/dr, app/lib/dr2
                 python3 tools/build_dr.py --check               # проверка (tools/check_dr.py)
Источники и коммиты — словарь REPOS ниже (то же в app/lib/CREDITS.txt).

dr/index.json: {роль: [{f, src, pack, orig, lic, len, pk, rm, dc, ct, lo, br, tn, bz, g, cut}], ..., _credits, _stats}. Поля как у smp/index.json
(pk — ПИК в дБ, как у smp; пак — поле `pack`: 'sg' = stargate, 'lm' = LMMS), g — множитель выравнивания RMS внутри роли (расчёт как в tools/build_feat.py).
Роли те же, что у smp: kick snare clap hat ohat perc crash (toms/клавесы/кубзвонки/рим — в perc).
dr2/index.json: {_license, _url, inst: {имя: {tag, lv, author, license, url, descr, loop?, zones: [{f, root, len}]}}} — формат app/lib/index.json;
у sustain-инструментов loop = [1.6, 3.9] с (общий для всех зон, как у violins/horn): файл = атака + тело из петли SFZ, склеенное кроссфейдом до 4.6 с."""
import sys, os, re, json, subprocess, hashlib, shutil, glob
import numpy as np, soundfile as sf
from scipy.signal import resample_poly, butter, sosfilt
from fractions import Fraction

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
DR = os.path.join(ROOT, 'app', 'lib', 'dr'); DR2 = os.path.join(ROOT, 'app', 'lib', 'dr2')
SR = 44100
REPOS = {  # имя: (url, коммит, лицензия)
    'sg': ('https://github.com/stargatedaw/stargate-sample-pack', 'dbfd6ec52d4ed53b60bdbea5fc6adf295127c027', 'CC0 1.0'),
    'lm': ('https://github.com/LMMS/assets', 'bc09e0745c69c73bd6c3112122031e4963ce3876', 'CC0 1.0'),
    'fp_synth-bass-1': ('https://github.com/freepats/synth-bass-1', '17095d4d23e960b0566489dc506cc858e3b50e0b', 'CC0 1.0'),
    'fp_synth-bass-2': ('https://github.com/freepats/synth-bass-2', '66e5cee74977d2b7804ce9820c1667e7aaf3737f', 'CC0 1.0'),
    'fp_synth-brass-1': ('https://github.com/freepats/synth-brass-1', 'a2d2111daae3e45761c5cabd480f4c60258bd645', 'CC0 1.0'),
    'fp_synth-brass-2': ('https://github.com/freepats/synth-brass-2', 'd62f2c8af4553fb3282cb7509ac5dbc2c429937b', 'CC0 1.0'),
    'fp_synth-strings-1': ('https://github.com/freepats/synth-strings-1', 'c0ecbfd69cc242703c6342fcb3a7ffe8cd493ec7', 'CC0 1.0'),
    'fp_synth-strings-2': ('https://github.com/freepats/synth-strings-2', '1f4f3ba29bcbbb182fa9843f3e3acb463155e9aa', 'CC0 1.0'),
    'fp_new-age': ('https://github.com/freepats/new-age', 'f277fa2463180f2aee6f481c3d08644533f3ce98', 'CC0 1.0'),
    'fp_sweep-pad': ('https://github.com/freepats/sweep-pad', 'ed3e294fcec8c3ea3ec84471f8c7a75bc09eba04', 'CC0 1.0'),
}
SGD = 'stargate-sample-pack'      # корень сэмплов внутри клона
LMD = 'Samples/Sample library/Drums'

# ---------------------------------------------------------------- лимиты по ролям
LIM = {'kick': .9, 'snare': .7, 'clap': .7, 'hat': .25, 'ohat': .9, 'perc': .6, 'crash': .9}
CAP = {'kick': 50, 'snare': 50, 'clap': 28, 'hat': 50, 'ohat': 24, 'perc': 40, 'crash': 14}      # сумма 256 <= 260
Q = {'kick': 4, 'snare': 3, 'clap': 3, 'hat': 3, 'ohat': 3, 'perc': 3, 'crash': 3}
ROLES = list(LIM)
TGT_PK = -1.5          # пик, дБ (после кодека проверяется <= -0.18 дБ = 0.98)

def run(*a, **k): return subprocess.run(a, check=True, **k)

def fetch(dst):
    os.makedirs(dst, exist_ok=True)
    for name, (url, sha, _) in REPOS.items():
        d = os.path.join(dst, name)
        if os.path.isdir(os.path.join(d, '.git')) and subprocess.run(['git', '-C', d, 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip() == sha:
            print('ok', name, sha[:7]); continue
        os.makedirs(d, exist_ok=True)
        run('git', '-C', d, 'init', '-q'); subprocess.run(['git', '-C', d, 'remote', 'add', 'origin', url], capture_output=True)
        run('git', '-C', d, 'fetch', '-q', '--depth', '1', 'origin', sha); run('git', '-C', d, 'checkout', '-q', 'FETCH_HEAD')
        print('fetched', name, sha[:7])

# ---------------------------------------------------------------- признаки (расчёт как в tools/build_feat.py)
def feat(x, sr):
    from scipy.signal import lfilter
    if len(x) < 64: x = np.pad(x, (0, 64 - len(x)))
    pk = float(np.abs(x).max()) + 1e-9; n = int(.12 * sr); seg = x[:n]; rm = float(np.sqrt(np.mean(seg ** 2)) + 1e-9)
    w = int(.01 * sr); env = np.sqrt(np.convolve(x ** 2, np.ones(w) / w, 'same')); i0 = int(np.argmax(env)); thr = env[i0] * 10 ** (-35 / 20)
    below = np.where(env[i0:] < thr)[0]; dc = (below[0] if len(below) else len(env) - i0) / sr * 1000
    m = min(len(x), 8192); S = np.abs(np.fft.rfft(x[:m] * np.hanning(m))) ** 2 + 1e-18; fr = np.fft.rfftfreq(m, 1 / sr); tot = S.sum()
    ct = float((fr * S).sum() / tot); lo = float(S[fr < 150].sum() / tot); br = float(S[fr > 5000].sum() / tot)
    k = (fr > 30) & (fr < 12000); fl = float(np.exp(np.mean(np.log(S[k]))) / np.mean(S[k])); tn = float(np.clip(1 - fl ** .25, 0, 1))
    bz = 0
    try:
        b_ = 1 - np.exp(-2 * np.pi * 220 / sr); y1 = lfilter([b_], [1, -(1 - b_)], x); y2 = lfilter([b_], [1, -(1 - b_)], y1); h = int(.002 * sr); w2 = int(.025 * sr); cs = np.concatenate([[0], np.cumsum(y2 ** 2)])
        nn = max(0, (len(y2) - w2) // h); e = np.array([np.sqrt((cs[i * h + w2] - cs[i * h]) / w2) for i in range(nn)]) if nn > 8 else np.zeros(8); g0 = e.max() + 1e-12
        pkk = [i for i in range(3, len(e) - 3) if e[i] >= e[i - 3:i + 4].max() and e[i] > .2 * g0]
        for a_, b2 in zip(pkk, pkk[1:]):
            if (b2 - a_) * h / sr < .07 and e[a_:b2 + 1].min() < .6 * min(e[a_], e[b2]) and e[b2] > .5 * e[a_]: bz = 1; break
    except Exception: pass
    return dict(bz=bz, pk=round(20 * np.log10(pk), 1), rm=round(20 * np.log10(rm), 1), dc=int(min(dc, 5000)), ct=int(ct // 10 * 10), lo=round(lo, 2), br=round(br, 2), tn=round(tn, 2))

# ---------------------------------------------------------------- чтение/подготовка
def load_mono(path):
    x, sr = sf.read(path, dtype='float64', always_2d=True); x = x.mean(1)
    if sr != SR:
        f = Fraction(SR, sr).limit_denominator(1000); x = resample_poly(x, f.numerator, f.denominator)
    return x

def prep(x, role):
    """срез тишины в начале/конце, удаление постоянной составляющей, лимит длительности, фейд-аут, нормализация пика. -> (x, info) | (None, причина)"""
    if np.abs(x).max() < 1e-4: return None, 'тишина'
    x = x - np.median(x)      # постоянная составляющая
    pk0 = np.abs(x).max(); x = x / pk0
    if (np.abs(x) > .995).mean() > (.08 if role == 'kick' else .015): return None, 'клиппинг источника (плоские вершины)'
    nz = np.where(np.abs(x) > 10 ** (-48 / 20))[0]
    if not len(nz): return None, 'тишина'
    a = max(0, nz[0] - int(.0005 * SR)); b = min(len(x), nz[-1] + int(.01 * SR)); x = x[a:b].copy()
    if len(x) < int(.012 * SR): return None, 'слишком короткий'
    cut = 0; n = int(LIM[role] * SR)
    if len(x) > n: x = x[:n].copy(); cut = 1
    env_end = float(np.sqrt(np.mean(x[-int(.01 * SR):] ** 2)) + 1e-12)
    fade_ms = 5 if env_end < 10 ** (-42 / 20) else 20   # хвост ещё слышен -> фейд длиннее, чтобы не было щелчка
    k = min(int(fade_ms / 1000 * SR), len(x) // 2); x[-k:] *= np.linspace(1, 0, k) ** 2 if k else 1
    x = x * 10 ** (TGT_PK / 20) / (np.abs(x).max() + 1e-12)
    return x, dict(cut=cut, fade=fade_ms)

def encode(x, dst, q):
    wav = dst + '.tmp.wav'; sf.write(wav, x.astype(np.float32), SR)
    run('ffmpeg', '-y', '-loglevel', 'error', '-i', wav, '-ac', '1', '-ar', str(SR), '-c:a', 'libvorbis', '-q:a', str(q), dst); os.remove(wav)

# ---------------------------------------------------------------- кандидаты (роль, имя файла-источника, пак)
def cands_sg(base):
    R = os.path.join(base, 'sg', SGD); out = []
    def add(role, rel, tag): out.append((role, os.path.join(R, rel), 'sg', 'stargate/' + tag, rel))
    for f in sorted(glob.glob(f'{R}/fugue-state-audio/drums/*/*.wav')):
        rel = os.path.relpath(f, R); n = os.path.basename(f); d = f.split('/')[-2]
        role = {'kicks': 'kick', 'snares': 'snare', 'claps': 'clap', 'percussion': 'perc', 'toms': 'perc'}.get(d)
        if d == 'hihats': role = 'ohat' if 'hatopen' in n else 'hat'
        if d == 'cymbals': role = 'crash' if ('crash' in n or 'cymbal' in n) else None   # ride не берём
        if role: add(role, rel, 'fugue-state-audio')
    for f in sorted(glob.glob(f'{R}/stargate/kicks/*.wav')): add('kick', os.path.relpath(f, R), 'stargate')
    for f in sorted(glob.glob(f'{R}/stargate/hats/*.wav')): add('hat', os.path.relpath(f, R), 'stargate')
    # freesound (CC0, выборочно, оригинальные имена сохранены): только электронные/хард
    FS = {'kick': ['safari-kick-2', 'kick-drum-1', 'knife-party-like-kick', 'synth-kick-3', 'hardstyle-rawstyle-kick-8'],
          'snare': ['tapesnare-5', 'tapesnare-18', 'tapesnare-21', 'ai-snare-20', 'brian-snare-loud'],
          'clap': ['hip-hop-clap', '__claps', 'sami-kullstrom__clap'], 'hat': ['electronic-closed-hat-9', 'hihat-closed-raw-03-gate-eq'],
          'ohat': ['mini-909ish-open-hat', 'mini-open-hihat', 'electronic-open-hat-7', 'hat-open3'], 'crash': ['analog-cymbal'], 'perc': ['fd808a-rimshot']}
    for f in sorted(glob.glob(f'{R}/freesound/drums/**/*.*', recursive=True)):
        n = os.path.basename(f)
        if not n.lower().endswith(('.wav', '.aiff', '.aif', '.flac')): continue
        for role, keys in FS.items():
            if any(k in n for k in keys): add(role, os.path.relpath(f, R), 'freesound'); break
    return out

LM_EXCL = re.compile(r'acoustic|jazz|orchestral|cajon|conga|bongo|tumba|quinto|madal|latin|stick|timp|wood|brush|buzz|flam|bow|swell|china|splash|cymbal|ride|metronome|snap|triangle|vibraslap|guiro|agogo|ghantee|sleigh|tambourine|cabasa|shaker|bell - c6', re.I)
def cands_lm(base):
    R = os.path.join(base, 'lm', LMD); out = []
    MAP = {'Kicks': 'kick', 'Snares': 'snare', 'Claps': 'clap', 'Hi-hats': None, 'Crashes': 'crash', 'Toms': 'perc', 'Misc': 'perc', 'Claves': 'perc', 'Bells': 'perc'}
    for d, role in MAP.items():
        for f in sorted(glob.glob(f'{R}/{d}/*.flac')):
            n = os.path.splitext(os.path.basename(f))[0]
            if LM_EXCL.search(n) and not (d == 'Misc' and re.search(r'rim shot|experimental|perc', n, re.I) and not re.search(r'stick|snap', n, re.I)): continue
            if d == 'Bells' and not re.search(r'cowbell|synth', n, re.I): continue
            if d == 'Toms' and not re.search(r'tomsynth|kick tom', n, re.I): continue      # акустические томы не берём
            r = role
            if d == 'Hi-hats': r = 'ohat' if re.search(r'OHH', n) else 'hat'
            out.append((r, f, 'lm', 'LMMS/Sample library/Drums/' + d, os.path.relpath(f, R)))
    return out

# ---------------------------------------------------------------- отбор (farthest-point по признакам)
def fvec(f):
    return np.array([np.log10(max(f['ct'], 20)) / .22, np.log10(f['dc'] + 20) / .25, f['lo'] / .25, f['br'] / .25, f['tn'] / .3, np.log10(f['len'] + .01) / .3, (f['rm'] - f['pk']) / 6.])

def build_drums(base):
    os.makedirs(DR, exist_ok=True)
    for f in glob.glob(DR + '/*'): os.remove(f)
    cand = cands_sg(base) + cands_lm(base); stats = {r: {'cand': 0, 'rej': {}} for r in ROLES}
    def rej(role, why): stats[role]['rej'][why] = stats[role]['rej'].get(why, 0) + 1
    pool = {r: [] for r in ROLES}; seen = {}
    for role, path, pack, srcname, rel in cand:
        stats[role]['cand'] += 1
        try: x = load_mono(path)
        except Exception as e: rej(role, 'не читается'); continue
        x, info = prep(x, role)
        if x is None: rej(role, info); continue
        h = hashlib.sha1(np.round(x[:int(.3 * SR)] * 2000).astype(np.int16).tobytes()).hexdigest()
        if h in seen: rej(role, 'дубль по хэшу аудио'); continue
        seen[h] = 1
        f = feat(x, SR); f['len'] = round(len(x) / SR, 3)
        # --- правила пригодности по признакам (электронные/trap/drill/phonk/lofi)
        why = None
        if role == 'kick':
            if f['lo'] < .45: why = 'кик без суб-низа (lo<.45)'
            elif f['ct'] > 1800: why = 'кик слишком светлый (ct>1800)'
            elif f['len'] < .06: why = 'кик слишком короткий'
        elif role == 'snare':
            if f['lo'] > .4: why = 'снейр с кик-низом'
            elif f['ct'] < 600: why = 'снейр глухой (ct<600)'
            elif f['dc'] > 650: why = 'снейр с долгим хвостом'
        elif role == 'clap':
            if f['lo'] > .12: why = 'клэп с низом'
            elif f['ct'] < 1200: why = 'клэп глухой'
        elif role == 'hat':
            if f['ct'] < 5000 or f['br'] < .3: why = 'хэт тёмный (ct<5000)'
            elif f['dc'] > 220: why = 'закрытый хэт с долгим хвостом'
        elif role == 'ohat':
            if f['ct'] < 4000 or f['br'] < .25: why = 'открытый хэт тёмный'
            elif f['dc'] < 110: why = 'открытый хэт без хвоста'
        elif role == 'perc':
            if f['ct'] < 150: why = 'перкуссия глухая (ct<150)'
            elif f['lo'] > .85 and f['dc'] > 350: why = 'перкуссия — длинный бас'
        elif role == 'crash':
            if f['ct'] < 2500 or f['br'] < .25: why = 'крэш тёмный'
        if why: rej(role, why); continue
        pool[role].append(dict(x=x, f=f, info=info, pack=pack, src=srcname, orig=rel))
    res = {}
    for role in ROLES:
        P = pool[role]; V = [fvec(p['f']) for p in P]; sel = []
        # затравка: самая «средняя» по роли, затем farthest-point
        if P:
            order = []
            md = np.full(len(P), 1e9)
            c = np.mean(V, 0); i = int(np.argmin([np.linalg.norm(v - c) for v in V])); order.append(i)
            md = np.minimum(md, [np.linalg.norm(v - V[i]) for v in V])
            while len(order) < min(CAP[role], len(P)):
                md_ = md.copy(); md_[order] = -1; j = int(np.argmax(md_))
                if md_[j] < .35: break          # остальные почти неотличимы по признакам
                order.append(j); md = np.minimum(md, [np.linalg.norm(v - V[j]) for v in V])
            sel = order
        nd = 0
        for j in range(len(P)):
            if j not in sel:
                dmin = min(np.linalg.norm(V[j] - V[i]) for i in sel) if sel else 9
                rej(role, 'почти дубль по признакам (расстояние <.35)' if dmin < .35 else 'сверх лимита роли (разнообразие)')
        res[role] = [P[j] for j in sorted(sel, key=lambda j: (P[j]['f']['ct'], P[j]['f']['dc']))]
    ix = {}; total = 0
    for role in ROLES:
        ix[role] = []
        for k, p in enumerate(res[role]):
            fn = f'{role}_{k:02d}.ogg'; encode(p['x'], os.path.join(DR, fn), Q[role])
            y, sr = sf.read(os.path.join(DR, fn), dtype='float64'); y = y if y.ndim == 1 else y.mean(1)
            pk = np.abs(y).max(); sc = 1.0
            for _ in range(6):          # кодек Vorbis даёт овершут пика: перекодируем с запасом, пока декодированный пик не <= .95
                if pk <= .95: break
                sc *= .93 / pk; encode(p['x'] * sc, os.path.join(DR, fn), Q[role]); y, sr = sf.read(os.path.join(DR, fn), dtype='float64'); y = y if y.ndim == 1 else y.mean(1); pk = np.abs(y).max()
            f = feat(y, sr)      # признаки по ФАКТИЧЕСКОМУ файлу (после кодека)
            it = {'f': fn, 'src': p['src'], 'pack': p['pack'], 'orig': p['orig'], 'lic': 'CC0', 'len': round(len(y) / sr, 2)}; it.update(f); it['cut'] = p['info']['cut']
            ix[role].append(it); total += os.path.getsize(os.path.join(DR, fn))
    for role, v in ix.items():          # выравнивание: RMS роли к медиане, пик после усиления <= -1 дБ (как build_feat.py)
        if not v: continue
        med = float(np.median([it['rm'] for it in v]))
        for it in v: g = 10 ** ((med - it['rm']) / 20); g = min(g, 10 ** ((-1 - it['pk']) / 20)); it['g'] = round(float(np.clip(g, .4, 2.5)), 2)
    ix['_credits'] = {
        'sg': 'stargatedaw/stargate-sample-pack (fugue-state-audio синтез-киты, stargate/*, freesound/drums выборочно) — CC0, коммит dbfd6ec; кредит не требуется',
        'lm': 'LMMS/assets, Samples/Sample library/Drums — CC0, коммит bc09e07 (авторы: Markus Hakala, Subaqueous, Deficio, Ian Sannar и др.); кредит не требуется'}
    ix['_stats'] = {r: {'candidates': stats[r]['cand'], 'kept': len(ix[r]), 'rejected': stats[r]['rej']} for r in ROLES}
    json.dump(ix, open(os.path.join(DR, 'index.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
    print('dr: файлов', sum(len(ix[r]) for r in ROLES), 'МБ', round((total + os.path.getsize(os.path.join(DR, 'index.json'))) / 1048576, 2))
    for r in ROLES: print(' ', r, len(ix[r]), 'из', stats[r]['cand'])

# ---------------------------------------------------------------- FreePats (dr2)
NN = {'C': 0, 'D': 2, 'E': 4, 'F': 5, 'G': 7, 'A': 9, 'B': 11}
def sfz_regions(path):
    txt = open(path, encoding='utf-8', errors='replace').read(); txt = re.sub(r'//[^\n]*', '', txt)
    cur = {'global': {}, 'group': {}}; out = []
    for hdr, body in re.findall(r'<(\w+)>([^<]*)', txt):
        ops = dict(re.findall(r'(\w+)=(.*?)(?=\s+\w+=|\s*$)', body.strip(), re.S))
        if hdr == 'global': cur['global'] = ops; cur['group'] = {}
        elif hdr == 'group': cur['group'] = ops
        elif hdr == 'region': r = dict(cur['global']); r.update(cur['group']); r.update(ops); out.append(r)
    return out

# имя, репо, тег, уровень lv, sr, sustain?, автор, описание
INST = [
    ('sb1', 'fp_synth-bass-1', 'bass', .8, 32000, False, 'Synth Bass 1'),
    ('sb2', 'fp_synth-bass-2', 'bass', .8, 32000, False, 'Synth Bass 2 (имитация DX7-баса)'),
    ('sbr1', 'fp_synth-brass-1', 'brasssus', .5, 44100, True, 'Synth Brass 1'),
    ('sbr2', 'fp_synth-brass-2', 'brasssus', .5, 44100, True, 'Synth Brass 2'),
    ('sst1', 'fp_synth-strings-1', 'strsus', .5, 32000, True, 'Synth Strings 1'),
    ('sst2', 'fp_synth-strings-2', 'strsus', .5, 32000, True, 'Synth Strings 2'),
    ('nage', 'fp_new-age', 'pad', .5, 32000, True, 'New Age pad (GM 89)'),
    ('swp', 'fp_sweep-pad', 'pad', .5, 32000, True, 'Sweep pad (GM 96)'),
]
LOOP = (1.6, 3.9); DUR_SUS = 4.6; DUR_PLUCK = 3.0; ATT = 1.6

def match_phase(x, a_pt, region, win):
    """сдвиг точки входа в петлю: ищем в region позицию, где форма волны лучше всего продолжает x вокруг a_pt (кросс-корреляция окна win)"""
    ref = x[a_pt - win:a_pt]
    best, bj = -2, region[0]
    for j in range(region[0] + win, region[1], 2):
        c = np.dot(ref, x[j - win:j]) / (np.linalg.norm(ref) * np.linalg.norm(x[j - win:j]) + 1e-12)
        if c > best: best, bj = c, j
    return bj, best

def sustain_file(x, sr, ls, le):
    """атака ATT с из источника, затем тело: петля [ls,le] повторяется с равномощным кроссфейдом до DUR_SUS"""
    n_out = int(DUR_SUS * sr); att = int(ATT * sr)
    if le - ls < int(.35 * sr): return None
    loop = x[ls:le]; LL = len(loop); xf = int(min(.25 * sr, LL * .4))
    head = x[:min(att, ls)]
    if ls <= att:                       # петля начинается до конца атаки: берём источник как есть до le, затем зацикливаем
        base = x[:le].copy(); pos = le
    else:                               # длинная атака (пэд): склейка источника -> тело петли в точке с лучшей фазой
        j, c = match_phase(x, att, (ls + int(.05 * sr), le), int(.03 * sr))
        w = np.linspace(0, np.pi / 2, xf); tail_src = x[att - xf // 2: att + xf // 2 + 1] if False else None
        base = np.concatenate([x[:att - xf]]); seg_old = x[att - xf:att]; seg_new = x[j - xf:j]
        base = np.concatenate([base, seg_old * np.cos(w) + seg_new * np.sin(w)]); pos = j
        # продолжение из петли начиная с j до le
        base = np.concatenate([base, x[j:le]]);
    out = base
    while len(out) < n_out + xf:        # докладываем петлю кроссфейдом: конец out (последние xf) смешиваем с началом петли-продолжения
        tail_ref = out[-xf:]; nxt = x[ls - xf:ls] if ls - xf >= 0 else None
        if nxt is None: nxt = np.concatenate([np.zeros(xf - ls), x[:ls]])
        w = np.linspace(0, np.pi / 2, xf); mix = tail_ref * np.cos(w) + nxt * np.sin(w)
        out = np.concatenate([out[:-xf], mix, x[ls:le]])
    return out[:n_out]

def build_inst(base):
    os.makedirs(DR2, exist_ok=True)
    for f in glob.glob(DR2 + '/*'): os.remove(f)
    idx = {'_license': 'FreePats (Roberto Gerard, freepats.zenvoid.org) — CC0 1.0; кредит не требуется, указан в CREDITS.txt', '_url': 'https://freepats.zenvoid.org/Synthesizer/', 'inst': {}}
    tot = 0
    for name, repo, tag, lv, sr_out, sus, descr in INST:
        d = os.path.join(base, repo); sfz = glob.glob(d + '/*.sfz')[0]; seen = set(); zones = []
        for r in sfz_regions(sfz):
            s = r['sample']
            if s in seen: continue
            seen.add(s); root = int(r.get('pitch_keycenter') or r['key'])
            x, sr = sf.read(os.path.join(d, s), dtype='float64'); x = x.mean(1) if x.ndim > 1 else x
            if r.get('tune'):
                f = Fraction(2 ** (float(r['tune']) / 1200.0)).limit_denominator(4000); x = resample_poly(x, f.denominator, f.numerator)
            if r.get('volume'): x = x * 10 ** (float(r['volume']) / 20)
            nz = np.where(np.abs(x) > 10 ** (-48 / 20) * np.abs(x).max())[0]; st = nz[0] if len(nz) else 0
            x = x[st:]
            ls = int(r['loop_start']) - st if 'loop_start' in r else None; le = int(r['loop_end']) - st if 'loop_end' in r else None
            if sus and ls is not None and le is not None and r.get('loop_mode', 'loop_continuous') != 'no_loop':
                y = sustain_file(x, sr, max(ls, 0), min(le, len(x) - 1))
                if y is None: continue
                rel = int(.3 * sr)                      # хвост: движок сам делает release, но конец файла гасим
                y = y[:int(DUR_SUS * sr)].copy(); y[-rel:] *= np.linspace(1, 0, rel) ** 2
                a = y[int(.2 * sr):int(1.6 * sr)]
            else:
                n = int(DUR_PLUCK * sr); y = x[:n].copy(); k = int(.5 * sr)
                if len(y) > k: y[-k:] *= np.linspace(1, 0, k) ** 2
                a = y[:int(.4 * sr)]
            rms = np.sqrt((a ** 2).mean()) + 1e-9; y = y * (0.09 / rms) * (1.0 if tag != 'pad' else 1.0)
            pk = np.abs(y).max()
            if pk > .95: y = y * (.95 / pk)
            if sr != sr_out: f = Fraction(sr_out, sr).limit_denominator(1000); y = resample_poly(y, f.numerator, f.denominator)
            fn = f'{name}_{root}.ogg'; wav = os.path.join(DR2, '_t.wav'); sf.write(wav, y.astype(np.float32), sr_out)
            run('ffmpeg', '-y', '-loglevel', 'error', '-i', wav, '-ac', '1', '-ar', str(sr_out), '-c:a', 'libvorbis', '-q:a', '3', os.path.join(DR2, fn)); os.remove(wav)
            zones.append({'f': fn, 'root': root, 'len': round(len(y) / sr_out, 2)}); tot += os.path.getsize(os.path.join(DR2, fn))
        zones.sort(key=lambda z: z['root'])
        url, sha, _ = REPOS[repo]
        ent = {'tag': tag, 'lv': lv, 'author': 'Roberto Gerard (FreePats project, freepats.zenvoid.org)', 'license': 'CC0 1.0', 'url': url, 'descr': f'{descr}, FreePats (commit {sha[:7]})', 'zones': zones}
        if sus: ent['loop'] = list(LOOP)
        idx['inst'][name] = ent; print(f'{name}: {len(zones)} зон', f'корни {zones[0]["root"]}..{zones[-1]["root"]}')
    json.dump(idx, open(os.path.join(DR2, 'index.json'), 'w'), ensure_ascii=False, indent=0)
    print('dr2 МБ', round(tot / 1048576, 2))

if __name__ == '__main__':
    a = sys.argv[1:]
    if not a or a[0] in ('-h', '--help'): print(__doc__); sys.exit(0)
    if a[0] == '--fetch': fetch(a[1] if len(a) > 1 else '/tmp/srcs')
    elif a[0] == '--build':
        b = a[1] if len(a) > 1 else '/tmp/srcs'; build_drums(b); build_inst(b)
    elif a[0] == '--check': sys.exit(subprocess.call([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'check_dr.py')] + a[1:]))
