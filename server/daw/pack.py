"""Бит в Reaper из пака (нарезка скачанных битов, server/modal_pack.py) — АРАНЖИРОВЩИК со случайностью на каждый сид:
структура (интро / куплет / брейк / хук / аутро — разной длины), темп ±6%, сдвиг тональности, разные петли мелодии по секциям (подогнаны по ключу и темпу),
свинг и «живость» хэтов, филлы и дропы перед хуками, райзеры и удары на переходах, вариации 808, слои на втором хуке, случайные уровни и FX шины.
Кик/снейр/808 — по разметке бита A, хэты — по груву A или B; звучат наши киты, 808 — наш сэмпл по нотам. Сведение и мастер — в Reaper (build.lua).
python3 pack.py --pack <папка с pack.json> --genre trap --seed 3 --smp app/smp --wav out.wav --lua out.lua"""
import os, sys, json, random, argparse
import numpy as np
import soundfile as sf
sys.path.insert(0, os.path.dirname(__file__))
from daw import to_lua

LVL = {'drumloop': -14, 'kick': -13, 'snare': -17, 'hat': -25, 'ohat': -28, '808': -16, 'mel': -19, 'mel2': -24, 'bassloop': -17, 'fx': -22, 'clap': -18, 'perc': -24, 'crash': -27}   # дБ RMS там, где звучит
NEAR = {'atlanta': 'trap', 'detroit': 'trap', 'pluggnb': 'plugg', 'jerk': 'plugg'}
KITS = {'rage': ['tsairage', 'hard', 'supreme'], 'phonk': ['tsaiphonk', 'hard', 'tsk'], 'plugg': ['tsaiplugg', 'aplus', 'supreme'],
        'drill': ['hard', 'tsk', 'trap'], 'trap': ['hard', 'supreme', 'aplus', 'trap'], 'lofi': ['aplus', 'trippy', 'trap']}
SWING = {'trap': [0, 0, .05, .09], 'plugg': [0, .05, .09, .12], 'rage': [0, 0, 0, .04], 'phonk': [0, .05, .1], 'drill': [0, 0, .04], 'lofi': [.08, .12, .16]}
NOTES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']
GENRES = ['plugg', 'rage', 'phonk', 'trap', 'drill']

CTX = dict(pm=None, recent={}, publish_safe=False, gen_mel=False, state_dir=None, mel_log=[])   # контекст запроса: разбор подсказки пользователя и последние выбранные петли (ставит modal_ace до сборки)
# слова подсказки (RU+EN) → теги. Теги реально влияют на выбор петли (по звуковым признакам), темп, плотность барабанов, тембр голоса и тему текста
KW = [(r'dark|тёмн|темн|мрач|зл[оа]|evil|menac|sinister|ноч|night|тень|shadow|horror|хоррор', 'dark'),
      (r'soft|мягк|нежн|calm|спокой|chill|чилл|dream|мечт|lo-?fi|лоу-?фай|gentle|sleep|тих|quiet|ambient|эмбиент|relax', 'soft'),
      (r'aggress|агресс|hard|жестк|жёстк|angry|злой|rage|рейдж|energ|энерг|loud|гром|bounce|драйв|drive|heavy|тяжел|тяжёл', 'hard'),
      (r'bright|ярк|светл|sparkl|искр', 'bright'),
      (r'bell|колокол|звон|chime|music ?box|шкатул|glock|челест', 'bell'),
      (r'piano|пианин|рояль|keys|клавиш|ep\b|rhodes', 'piano'), (r'guitar|гитар|acoustic|акустик|pluck', 'guitar'),
      (r'synth|синт|pad\b|пэд|арпеджи|arp\b|electro|электро|wave|вейв', 'synth'), (r'bass|бас|808|саб|sub\b|низк', 'bass'),
      (r'sad|грустн|печал|тоск|меланхол|melanchol|cry|слёз|emotional|эмоцион', 'sad'), (r'happy|весел|радост|joy|fun\b|party|вечерин|bounc|playful|игрив', 'happy')]
GEN_KW = [(r'drill|дрилл', 'drill'), (r'phonk|фонк', 'phonk'), (r'plugg|плагг|плаг|pluggnb', 'plugg'), (r'rage|рейдж', 'rage'), (r'trap|трэп|трап', 'trap')]
VOX_KW = {'soft': 'soft gentle warm close-mic', 'dark': 'dark low-register moody', 'hard': 'aggressive punchy hard', 'bright': 'bright clear sweet',
          'sad': 'emotional tender melancholic', 'happy': 'playful cheerful bouncy', 'bass': 'low and deep'}
THEME_KW = {'dark': 'тьма, тени, ночной страх (dark shadows, midnight)', 'soft': 'нежность, тишина, сон (soft, dreamy, quiet)', 'hard': 'сила, злость, напор (power, rage, no brakes)',
            'bright': 'свет, звон, блеск (shine, bells, sparkle)', 'sad': 'грусть, потеря, дождь (sad, loss, rain)', 'happy': 'радость, вечеринка, свобода (joy, party, freedom)', 'bass': 'басс, вибрация, подвал (deep bass, vibration)',
            'piano': 'клавиши, ночной зал, воспоминание (piano keys, memory)', 'guitar': 'струны, дорога (strings, road)', 'synth': 'неон, киберпространство (neon, synthwave, cyber)'}


def parse_prompt(text):
    """подсказка пользователя → теги выбора. bpm_mul — множитель темпа, dens — soft|hard|None (плотность барабанов), vox — слова для тембра голоса, theme — тема текста"""
    import re
    t = (text or '').lower(); tags = []
    for rx, tg in KW:
        if re.search(rx, t) and tg not in tags: tags.append(tg)
    if re.search(r'bell|колокол|звон|chime|music ?box', t) is None and 'bell' in tags: tags.remove('bell')
    genre = next((g for rx, g in GEN_KW if re.search(rx, t)), None); bm = 1.0
    if re.search(r'slow|медлен|тормоз|неспеш', t): bm *= .9
    if re.search(r'fast|быстр|скор|speed|uptempo', t): bm *= 1.08
    if 'soft' in tags and bm == 1.0: bm = .95
    if 'hard' in tags and bm == 1.0: bm = 1.04
    dens = 'soft' if ('soft' in tags and 'hard' not in tags) else 'hard' if 'hard' in tags and 'soft' not in tags else None
    vox = ', '.join(VOX_KW[g] for g in tags if g in VOX_KW)
    theme = '; '.join(THEME_KW[g] for g in tags if g in THEME_KW)
    mode = 'minor' if ('dark' in tags or 'sad' in tags) and not ('happy' in tags or 'bright' in tags) else 'major' if ('happy' in tags or 'bright' in tags) and not ('dark' in tags or 'sad' in tags) else None
    return dict(text=(text or '')[:120], tags=tags, genre=genre, bpm_mul=round(bm, 3), dens=dens, vox=vox, theme=theme, mode=mode)


_FEAT = {}


def loop_feat(pack_dir, x):
    """звуковые признаки петли мелодии (яркость, плоскость спектра, плотность атак, доля баса/верха, громкость) — по ним тег подсказки превращается в выбор"""
    k = x['id']
    if k in _FEAT: return _FEAT[k]
    f = None
    try:
        import librosa
        y, sr = librosa.load(os.path.join(pack_dir, x['files']['mel']), sr=22050, mono=True, duration=10)
        S = np.abs(librosa.stft(y, n_fft=1024)) ** 2; fr = librosa.fft_frequencies(sr=sr, n_fft=1024); tot = S.sum() + 1e-9
        f = dict(cen=float(librosa.feature.spectral_centroid(y=y, sr=sr).mean()), flat=float(librosa.feature.spectral_flatness(y=y).mean()),
                 onset=len(librosa.onset.onset_detect(y=y, sr=sr)) / max(1.0, len(y) / sr), lo=float(S[fr < 300].sum() / tot), hi=float(S[fr > 3000].sum() / tot), rms=float(np.sqrt((y ** 2).mean())))
    except Exception: f = None
    _FEAT[k] = f; return f


def tag_score(tags, f, st):
    if not f or not tags: return 0.0
    z = lambda k: (f[k] - st[k][0]) / st[k][1]; s = 0.0
    if 'dark' in tags: s += -z('cen') - .5 * z('hi')
    if 'bright' in tags: s += z('cen') + .5 * z('hi')
    if 'bell' in tags: s += z('cen') - .5 * z('onset')
    if 'soft' in tags: s += -.7 * z('onset') - .5 * z('rms')
    if 'hard' in tags: s += .5 * z('onset') + .5 * z('rms')
    if 'piano' in tags: s += -abs(z('cen')) - .6 * z('flat') - .3 * abs(z('onset'))
    if 'guitar' in tags: s += -abs(z('cen') + .3) + .3 * z('onset') - .4 * z('flat')
    if 'synth' in tags: s += z('flat') + .3 * z('hi')
    if 'bass' in tags: s += .8 * z('lo')
    return float(np.clip(s, -4, 4))


def feat_stats(fs):
    fs = [f for f in fs if f]
    return {k: (float(np.mean([f[k] for f in fs])), float(np.std([f[k] for f in fs])) + 1e-9) for k in ('cen', 'flat', 'onset', 'lo', 'hi', 'rms')} if fs else {}


def arms(f, win=.35):
    x, sr = sf.read(f, dtype='float32', always_2d=True); x = x.mean(1)
    if win: x = x[:int(win * sr)]
    a = np.abs(x) > np.abs(x).max() * .05
    return float(np.sqrt((x[a] ** 2).mean())) if a.any() else 1.0


def pick_kit(smp, genre, R):
    idx = json.load(open(os.path.join(smp, 'index.json'))); out = {}
    for c in ['kick', 'snare', 'hat', 'ohat', '808', 'clap', 'perc', 'crash']:
        pool = []
        for s in KITS.get(genre, KITS['trap']) + ['tsai', 'trap']:
            pool = [e for e in idx.get(c, []) if e.get('src') == s]
            if c == '808': pool = [e for e in pool if e.get('hz') and 28 < e['hz'] < 80]
            if pool and R.random() < .75: break
        pool = pool or [e for e in idx.get(c, []) if (c != '808' or (e.get('hz') and 28 < e['hz'] < 80))]
        if pool: out[c] = R.choice(pool)
    return out


def semis(a, b): return (NOTES.index(b) - NOTES.index(a) + 6) % 12 - 6   # на сколько полутонов сдвинуть петлю в тональности b, чтобы она встала в a


def fx_wavs(dirn, BAR, R):
    """райзер (шум с нарастанием, 2 такта) и удар-импакт (спад 808 + шум) — генерируются под темп трека"""
    sr = 44100; n = int(2 * BAR * sr); rng = np.random.default_rng(R.randrange(1 << 30)); t = np.arange(n) / sr
    ns = rng.standard_normal((2, n)).astype('float32'); ns = np.diff(ns, axis=1, prepend=0)   # приподнять верх
    env = (t / t[-1]) ** 2.2; ph = np.cumsum(220 * 2 ** (t / t[-1] * 2.3)) / sr; sw = np.sin(2 * np.pi * ph) * .35
    ris = (ns * .5 + sw) * env; ris[:, -int(.03 * sr):] *= np.linspace(1, 0, int(.03 * sr))
    n2 = int(1.6 * sr); t2 = np.arange(n2) / sr; f = 30 + 110 * np.exp(-t2 * 9); sub = np.sin(2 * np.pi * np.cumsum(f) / sr) * np.exp(-t2 * 2.2)
    imp = np.stack([sub + rng.standard_normal(n2) * np.exp(-t2 * 7) * .25] * 2)
    out = {}
    for nm, x in (('riser', ris), ('impact', imp)):
        x = x / (np.abs(x).max() + 1e-9) * .8; p = os.path.join(dirn, f'fx_{nm}_{seed_tag(R)}.wav'); sf.write(p, x.T.astype('float32'), sr); out[nm] = p
    return out


def seed_tag(R): return '%x' % (id(R) & 0xffff)


# ---- генератор барабанов по жанру: идиоматичные кик/снейр и хэты с роллами (1/32, триоли 1/16T и 1/8T). Формат как у разметки пака:
# k/s — [[шаг 0..127 (1/16 на 8 тактов), сила]], h — [[позиция в 1/32 (может быть дробной — триоли), сила, скорость сэмпла]]
KICKB = {'trap': [[0, 7, 10], [0, 6, 10, 11], [0, 3, 10], [0, 10, 14], [0, 7, 11, 14]],
         'drill': [[0, 6, 10], [0, 3, 6, 10], [0, 11], [0, 6, 13], [0, 10, 11]],
         'rage': [[0, 3, 6, 10, 11], [0, 2, 6, 10, 14], [0, 6, 7, 10, 13], [0, 3, 8, 10]],
         'plugg': [[0, 10], [0, 7, 10], [0, 3, 10], [0, 11, 14]],
         'phonk': [[0, 6, 10], [0, 3, 6, 10], [0, 7, 10, 11], [0, 2, 10]]}


def gen_drums(genre, R, dens=None):
    g = genre if genre in KICKB else 'trap'; KB = KICKB[g]; a, b = R.sample(KB, 2); k, sn, h = [], [], []
    hb = R.choice({'trap': [2, 4, 4], 'drill': [4], 'rage': [2, 2, 4], 'plugg': [4, 4, 2], 'phonk': [2, 4]}[g])   # основа хэтов: 2 = 1/16, 4 = 1/8 (в 1/32)
    if dens == 'soft': hb = 4
    elif dens == 'hard': hb = 2
    rp_ = .5 if dens == 'soft' else 1.5 if dens == 'hard' else 1.0   # множитель шанса роллов
    for bar in range(8):
        kb = a if bar % 2 == 0 else (b if bar % 4 == 3 or R.random() < .5 else a)
        for st in kb: k.append([bar * 16 + st, 1.0 if st == 0 else R.uniform(.75, .95)])
        if g == 'drill':   # дрилл: снейр на 3-й доле, во втором такте пары — ещё и на «4-и», плюс тихие призраки
            sn.append([bar * 16 + 8, 1.0])
            if bar % 2 == 1: sn.append([bar * 16 + R.choice([14, 15, 11]), .85])
            if R.random() < .4: sn.append([bar * 16 + R.choice([3, 5, 13]), .35])
        elif g == 'phonk' and R.random() < .5: sn += [[bar * 16 + 4, .95], [bar * 16 + 12, 1.0]]
        else:
            sn.append([bar * 16 + 8, 1.0])
            if g == 'plugg' and R.random() < .25: sn.append([bar * 16 + 15, .5])
        # хэты: ровная основа + 1–2 ролла на такт в случайных долях (в конце такта чаще)
        base = [j for j in range(0, 32, hb)]; rolls = {}
        for beat in range(4):
            if R.random() < (.12 + .25 * (beat == 3) + (.15 if g in ('trap', 'drill', 'rage') else 0)) * rp_:
                rolls[beat] = R.choice(['32', 't16', 't16', 't8'] if g != 'drill' else ['t16', 't8', 't8'])
        for j in base:
            if j // 8 not in rolls: h.append([bar * 32 + j, .85 if j % 8 == 0 else .6, 1.0])
        for beat, kind in rolls.items():
            n, stp = {'32': (8, 1.0), 't16': (6, 8 / 6), 't8': (3, 8 / 3)}[kind]; up = R.random() < .5
            for q in range(n): h.append([bar * 32 + beat * 8 + q * stp, .45 + .45 * q / max(1, n - 1), 1.0 + (.18 * q / max(1, n - 1) if up else 0)])
    return dict(k=k, s=sn, h=sorted(h), gen=True)


def make_form(R, genre):
    """случайная структура: список секций (имя, такты, барабаны, 808, мелодия, вокал, слой); интро/хуки/куплеты разной длины, иногда брейк и билд"""
    S = lambda name, bars, **k: dict(name=name, bars=bars, drums=k.get('drums', 'full'), b808=k.get('b808', True), mel=k.get('mel', 1.0), vox=k.get('vox', False), layer=k.get('layer', False), loop=k.get('loop', 0), hv=k.get('hv', 'A'))
    F = [S('intro', R.choice([4, 4, 4, 8]), drums=R.choice(['hats', 'light']), b808=R.random() < .5, mel=.9)]
    F.append(S('verse', 8, drums='light', mel=.8, vox=True, loop=1, hv=R.choice(['sparse', 'B'])))
    F.append(S('hook', 8, vox=True, hv=R.choice(['A', 'A', 'roll'])))
    # между хуками всегда что-то другое: второй куплет и/или брейк (два хука подряд = одна фраза 4 раза — скучно)
    mid = R.choice(['verse', 'verse', 'break+verse', 'break'])
    if 'break' in mid: F.append(S('break', R.choice([2, 4]), drums='hats', b808=True, mel=.95, vox=True, loop=0))
    if 'verse' in mid: F.append(S('verse', 8, drums='light', mel=.8, vox=True, loop=R.choice([1, 2]), hv=R.choice(['sparse', 'B', 'roll'])))
    if mid == 'break': F[-1]['bars'] = 4
    tot = lambda: sum(x['bars'] for x in F)
    F.append(S('hook', 16 if tot() + 16 + 4 <= 48 and R.random() < .2 else 8, vox=True, layer=R.random() < .6, loop=0, hv=R.choice(['roll', 'A'])))
    F.append(S('outro', 4, drums=R.choice(['kick', 'hats', 'none']), b808=R.random() < .5, mel=.6))
    return F


FX_CHOPS = False      # чопы мелодии на хуках (v3), по умолчанию выкл
FX_VERSE2_LP = False  # отдельная глухая дорожка мелодии во 2-м куплете (v3)
FX_OCT_DOWN = False   # слой голоса октавой ниже на хуках (v4)
FX_VOX_STUTTER = False  # повтор последнего слова фразы 4–8 раз на главном голосе: пользователь слышит как «заикание» — выкл
FX_VERSE_TAIL = False # дубли хвостов фраз в куплетах (v4)


def mel_split(it, ds, chops, duck, T, cuts2=(), xf=.03, dg=.71):
    """Длинный зацикленный айтем мелодии режем на куски: под голосом громкость -3 дБ (кроссфейд), в окнах chops — вместо мелодии 8 коротких повторов."""
    if not it.get('loop') or it['d'] < 1.0:   # короткие куски (ответы второй партии, обратные хвосты): под голосом тоже -3 дБ
        m_ = it['t'] + it['d'] / 2
        return [dict(it, v=it['v'] * dg) if any(x <= m_ < y for x, y in duck) else it]
    if not (chops or duck or cuts2): return [it]
    e = it['t'] + it['d']; cuts = list(chops) + list(cuts2); inn = lambda a, rs: any(x <= a < y for x, y in rs)
    pts = sorted({it['t'], e} | {x for ab in cuts + duck for x in ab if it['t'] < x < e})
    segs = []
    for a, b in zip(pts, pts[1:]):
        m = (a + b) / 2
        if inn(m, cuts): continue
        g = dg if inn(m, duck) else 1.0
        if segs and abs(segs[-1][1] - a) < 1e-6 and segs[-1][2] == g: segs[-1][1] = b
        else: segs.append([a, b, g])
    src = lambda a: (it.get('off', 0) + (a - it['t']) * it['rate']) % ds
    out = []
    for k, (a, b, g) in enumerate(segs):
        nxt = k + 1 < len(segs) and abs(segs[k + 1][0] - b) < 1e-6; prv = k > 0 and abs(segs[k - 1][1] - a) < 1e-6
        out.append(dict(it, t=a, d=(b - a) + (xf if nxt else 0), v=it['v'] * g, off=src(a), fi=it.get('fi', .01) if a <= it['t'] + 1e-6 else (xf if prv else .004), fo=it.get('fo', .02) if b >= e - 1e-6 else (xf if nxt else .004)))
    for a, b in chops:
        if not (it['t'] <= a and b <= e): continue
        g = dg if inn(a, duck) else 1.0; sl = (b - a) / 8
        for j in range(8): out.append(dict(it, t=a + j * sl, d=sl * .92, v=it['v'] * g * (.75 + .03 * j), off=src(a), loop=False, fi=.001, fo=.006))
    return out


def synth_mel(path, bpm, key, seed):
    """Своя мелодия (publish_safe): 8 тактов, минор, прогрессия i-VI-III-VII (или i-iv-VI-V), арпеджио 1/16 + мягкий пэд. Пишет стерео wav."""
    R = random.Random(seed); SRt = 44100; beat = 60 / bpm; n = int(32 * beat * SRt); out = np.zeros(n, dtype=np.float32)
    root = 45 + NOTES.index(key) % 12 if NOTES.index(key) < 7 else 33 + NOTES.index(key)   # около A2..G3
    prog = R.choice([[0, 8, 3, 10], [0, 5, 8, 7], [0, 10, 8, 7], [0, 3, 8, 10]])
    pats = [[0, 1, 2, 1, 0, 1, 2, 3], [2, 1, 0, 1, 2, 3, 2, 1], [0, 2, 1, 2, 0, 2, 3, 2]]; pat = R.choice(pats); oct_ = R.choice([12, 24])
    def tone(f, d, amp, pl=True):
        m = int(d * SRt); t = np.arange(m) / SRt; w = np.sin(2 * np.pi * f * t) + .5 * np.sin(4 * np.pi * f * t) * np.exp(-t * 6) + .25 * np.sign(np.sin(2 * np.pi * f * 1.003 * t)) * np.exp(-t * 9)
        e = np.exp(-t * (7 if pl else 1.2)) * np.minimum(1, t * 400) * (np.minimum(1, (d - t) * 60) if not pl else 1); return (amp * w * e).astype(np.float32)
    def add(t0, x): m_ = min(len(x), n - t0); out[t0:t0 + m_] += x[:m_] if m_ > 0 else 0
    hz = lambda m: 440 * 2 ** ((m - 69) / 12)
    for bar in range(8):
        r = root + prog[(bar // 2) % 4]; ch = [r, r + (3 if prog[(bar // 2) % 4] in (0, 5) else 4), r + 7, r + 12]
        for q in range(16):
            t0 = int((bar * 4 + q / 4) * beat * SRt); add(t0, tone(hz(ch[pat[q % 8] % 4] + oct_), .5 * beat, .22))
            if q % 8 == 0: add(t0, tone(hz(ch[1] + 12), 1.5 * beat, .06))
        if bar % 2 == 0:
            for c in ch[:3]:
                add(int(bar * 4 * beat * SRt), tone(hz(c + 12), 7.5 * beat, .07, pl=False))
    out = np.tanh(1.4 * out) * .7; sf.write(path, np.stack([out, out], 1), SRt, subtype='PCM_16'); return path


def own_mel(path, bpm, key, seed):
    """своя мелодия: сначала генератор по токенам пака (melgen, с анти-копией), иначе процедурная synth_mel. Лог — в CTX['mel_log'] → info.json"""
    sd = CTX.get('state_dir'); lg = None
    if sd:
        try:
            import melgen
            dn = (CTX.get('pm') or {}).get('dens'); dens = 's' if dn == 'soft' else 'd' if dn == 'hard' else 'm'
            r, lg = melgen.gen_wav(sd, path, bpm, key, seed, dens)
            if r: CTX['mel_log'].append(dict(lg, src='melgen', seed=seed)); return r
        except Exception as e: lg = dict(ok=False, err=str(e)[:100])
    CTX['mel_log'].append(dict(lg or {}, src='synth_mel', seed=seed)); return synth_mel(path, bpm, key, seed)


def build(pack_dir, genre, seed, smp, out_wav, drums='kit', vox=None, voxvol=0.0, secgain=None, xshift=0):
    R = random.Random(seed)
    if genre == 'auto': genre = R.choice(GENRES)
    P = json.load(open(os.path.join(pack_dir, 'pack.json')))
    L = [x for x in P if x['genre'] == genre] or [x for x in P if x['genre'] == NEAR.get(genre, 'trap')]
    L = [x for x in L if len(x['steps']['k']) >= 6 and len(x['b808']) >= 4] or L
    pm = CTX.get('pm') or parse_prompt(''); rec = CTX.get('recent') or {}; tags = pm['tags']
    base = lambda x: x['id'].rsplit('_L', 1)[0]
    rec_b = set(rec.get('A', [])) | set(rec.get('mels', []))   # последние выбранные базы петель — штраф, чтобы соседние треки не повторялись
    L.sort(key=lambda x: -x['score']); pool = L[:max(4, int(len(L) * .8))]   # самый большой пул: 80% лучших петель жанра (раньше — верхняя половина)
    fts = {x['id']: loop_feat(pack_dir, x) for x in pool} if tags else {}; stt = feat_stats(list(fts.values())) if tags else {}
    def wgt(x, mode_pref=True):
        w = 1.0; ts = tag_score(tags, fts.get(x['id']) if tags else None, stt) if stt else 0.0
        if tags: w *= float(np.exp(.9 * ts))
        if mode_pref and pm.get('mode') and x['mode'] == pm['mode']: w *= 2.2
        if base(x) in rec_b: w *= .12
        return w
    A = R.choices(pool, [wgt(x) for x in pool])[0]
    Bs = [x for x in L if base(x) != base(A) and abs(x['bpm'] / A['bpm'] - 1) < .1]
    B = R.choice(Bs) if Bs and R.random() < .6 else A
    # другие петли мелодии: тот же лад, близкий темп — подгоняем по ключу (полутона) и темпу (playrate); берём взвешенно по подсказке и свежести, сдвиг ключа ≤3 пт предпочтительнее
    Cs = [x for x in L if base(x) not in (base(A), base(B)) and x['mode'] == A['mode'] and abs(x['bpm'] / A['bpm'] - 1) < .1]
    for x in Cs:
        if tags and x['id'] not in fts: fts[x['id']] = loop_feat(pack_dir, x)
    Cw = [wgt(x, False) * (1.0 if abs(semis(A['key'], x['key'])) <= 3 else .25) for x in Cs]; Cp = []
    while Cs and len(Cp) < 2:
        i_ = R.choices(range(len(Cs)), Cw)[0]; Cp.append(Cs.pop(i_)); Cw.pop(i_)
    MEL = [A] + Cp; psafe = bool(CTX.get('publish_safe')); psf = None; CTX['mel_log'] = []
    if psafe or CTX.get('gen_mel'):   # публикация: мелодии только из петель со свободной лицензией, иначе своя синтез-мелодия (барабаны/808-рисунок — как есть, это «ощущение», не мелодия)
        free = [x for x in L if x.get('free_license')]
        if free and not CTX.get('gen_mel'):
            MEL = [x for x in MEL if x.get('free_license')] or [free[0]]; A = A if A.get('free_license') else MEL[0]; psf = 'free_loops'
        else:
            wd = os.path.dirname(os.path.abspath(out_wav)); MEL = [dict(x, files=dict(x['files'], mel=own_mel(os.path.join(wd, 'own_mel_%d.wav' % i), x['bpm'], x['key'], seed + i)), mode='minor', free_license=True) for i, x in enumerate(MEL)]
            A = MEL[0]; psf = 'publish_safe_fallback'
    bpm = round(A['bpm'] * R.uniform(.94, 1.06) * pm['bpm_mul']); T = 60 / bpm; S16 = T / 4; BAR = 4 * T
    shift = R.choice([-3, -2, -1, 0, 0, 1, 2, 3])   # общий сдвиг тональности (петли и 808)
    shift += xshift; shift = shift - 12 if shift > 6 else shift + 12 if shift < -6 else shift   # бит подстраивается под тональность голоса (голос не трогаем — без «хомяка»)
    sw = R.choice(SWING.get(genre, [0, .05])) * S16 * 2   # на сколько запаздывают нечётные шестнадцатые (свинг)
    kit = pick_kit(smp, genre, R); f = lambda c: os.path.abspath(os.path.join(smp, kit[c]['f']))
    FM = make_form(R, genre)
    for x_ in FM:   # плотность по подсказке
        if pm['dens'] == 'soft' and x_['name'] in ('verse', 'hook'): x_['hv'] = 'sparse'
        elif pm['dens'] == 'hard' and x_['name'] == 'hook': x_['hv'] = 'roll'
    tr = {}
    def hit(name, t, v=1.0, d=None, rate_=1.0):
        tr.setdefault(name, []).append(dict(t=round(max(0, t), 5), d=d or min(sf.info(f(name)).duration, 2.0), v=round(float(min(1.2, v)), 3), rate=rate_))
    k8 = kit.get('808'); hz8 = (k8 or {}).get('hz') or 44.0; d8 = sf.info(f('808')).duration if k8 else 0
    use_bassloop = (genre == 'drill' or not k8) and not (psafe and k8)   # скольжения drill нотами не повторить — берём живой бас из бита
    K = [x for x in A['steps']['k']]; SN = [x for x in A['steps']['s']]
    if len(SN) < 6: SN = [[16 * b + q, .9] for b in range(8) for q in ([4, 12] if genre == 'lofi' else [8])]
    sset = {i for i, _ in SN}; K = [x for x in K if x[0] not in sset]
    if len(K) > 36: th = sorted((v for _, v in K), reverse=True)[35]; K = [x for x in K if x[1] >= th or x[0] % 16 == 0]
    pa = [None] * 128   # 808: высота — из баса A (гармония мелодии), ритм — из A или (в режиме loop) из B
    for i, ln, m in sorted(A['b808']):
        for j in range(i, 128): pa[j] = m
    first = sorted(A['b808'])[0][2] if A['b808'] else 36; pa = [m if m is not None else first for m in pa]
    N808 = [[i, ln, pa[i]] for i, ln, m in B['b808']] if drums == 'loop' and B is not A and len(B['b808']) >= 4 else A['b808']
    HAT = {'A': A['steps']['h'], 'B': B['steps']['h']}
    # битсвитч: паттерн барабанов на секцию — разметка пака или два сгенерированных под жанр; второй куплет — другой, чем первый
    PATS = [dict(k=K, s=SN, h=None, gen=False), gen_drums(genre, R, pm['dens']), gen_drums(genre, R, pm['dens'])]
    for P_ in PATS[1:]:
        ss_ = {i for i, _ in P_['s']}; P_['k'] = [x for x in P_['k'] if x[0] not in ss_]
        ks_ = sorted(i for i, _ in P_['k']); P_['n8'] = [[i, max(1, min(8, (ks_[q + 1] if q + 1 < len(ks_) else 128) - i)), pa[i]] for q, i in enumerate(ks_)]   # 808 по кику своего паттерна
    order = [R.choice([1, 1, 2, 0])] * 3; secpat = {}; nv = 0   # один грув на весь трек (битсвитч рвал связку); разнообразие — плотность, роллы, филлы
    for si_, sec_ in enumerate(FM):
        if sec_['name'] == 'verse': secpat[si_] = order[0] if nv == 0 else order[2]; nv += 1
        elif sec_['name'] in ('hook', 'outro'): secpat[si_] = order[1]
        else: secpat[si_] = order[0]
    R2 = random.Random(seed * 131 + 7)   # развитие бита: отдельный генератор (не сдвигает остальной выбор)
    p2 = MEL[1] if len(MEL) > 1 else None   # вторая мелодическая партия: другая петля пака в том же ладу
    resp = ('mel2' if (p2 and R2.random() < .7) else '808' if not use_bassloop else ('mel2' if p2 else None))   # ответ на мелодию: второй партией или 808
    hook808 = not use_bassloop and R2.random() < .85; rev_on = R2.random() < .75
    dev = dict(p2=p2['id'] if p2 else None, p2_pitch=None, resp=resp, resp_bars=0, hook808=hook808, rev=0, ramps=0, extra_perc=0); m2 = {}; mcuts = []; rev_tr = []
    fxw = fx_wavs(os.path.dirname(os.path.abspath(out_wav)) or '.', BAR, R)
    mels = {}; mels_lp = {}; nvc = 0; lay = []; dl = []; fxi = []; bl = []; vitems = []; hooks = []; dbl = []
    drumloop = os.path.abspath(os.path.join(pack_dir, B['files']['drums'])); rateB = bpm / B['bpm']
    bar0 = 0; nh = 0
    # ---- FX-события (экспериментальность): 6–9 выбранных событий на трек, типов FX всего 5, детерминированно по сиду, только когда есть голос. Основной голос не транспонируем ----
    RF = random.Random(seed * 977 + 11); fxp = {}; fxev = []; gcuts = []; tape_win = None
    if vox:
        fxtypes = RF.sample(['stutter', 'tape', 'glitch'], min(RF.randint(6, 9), 3))   # без reverse-свелла голоса и pitched-чопов (adlib): на слух — «хор/ааа» не в бите   # типов всего 5: больше 5 random.sample не даст
        hk_ix = [i for i, x in enumerate(FM) if x['name'] == 'hook']; vs_ix = [i for i, x in enumerate(FM) if x['name'] == 'verse' and i + 1 < len(FM)]
        if 'tape' in fxtypes and vs_ix: fxp['tape'] = RF.choice(vs_ix)
        if 'glitch' in fxtypes and hk_ix: fxp['glitch'] = RF.choice(hk_ix)
    n8c = {}
    def n8k(PT_):   # 808 по киков паттерна (смена рисунка 808 на хуке): нота на каждый кик, где до следующего ≥2 шагов
        if id(PT_) not in n8c:
            ks = sorted({i for i, _ in PT_['k']}); out_ = [[i, max(1, min(8, (ks[q + 1] if q + 1 < len(ks) else 128) - i)), pa[i]] for q, i in enumerate(ks)]
            n8c[id(PT_)] = [x for x in out_ if x[1] >= 2] or out_
        return n8c[id(PT_)]
    def f8(m):   # высота 808 с общим сдвигом, свёрнутая в диапазон 28–50
        m += shift
        while m > 50: m -= 12
        while m < 28: m += 12
        return m
    third = 3 if A['mode'] == 'minor' else 4
    secrb = {}; nv_seen = 0; n_hooks = sum(1 for x in FM if x['name'] == 'hook')   # развитие бита: перкуссия с второго куплета и на хуках, удвоение на последнем хуке
    for si, sec in enumerate(FM):
        t0 = bar0 * BAR; nb = sec['bars']; nxt = FM[si + 1]['name'] if si + 1 < len(FM) else None
        if sec['name'] == 'verse': nv_seen += 1
        perc_pat = sorted(R.sample(range(16), R.choice([2, 3, 4])))
        perc_on = (sec['name'] == 'hook') or (sec['name'] == 'verse' and nv_seen >= 2)
        if sec['name'] == 'hook': hooks.append((t0, nb * BAR))
        if sec['vox']: vitems.append((t0, nb * BAR, sec['name']))
        # мелодия: петля нужной секции (loop → индекс в MEL, если петель меньше — берём A); ключ и темп подгоняем
        md = mels_lp if (FX_VERSE2_LP and sec['name'] == 'verse' and nvc == 1) else mels   # второй куплет: мелодия без верха (отдельная дорожка с фильтром)
        if sec['name'] == 'verse': nvc += 1
        M = MEL[0]   # одна петля мелодии на весь трек — иначе на стыке секций звучит как другой трек
        trn = R.choice(['fill', 'fill', 'drop808', 'drop808', 'stop', 'stutter']) if nxt == 'hook' else 'none'; stop = trn == 'stop'
        if si == fxp.get('tape') and trn in ('stop', 'stutter'): trn = 'fill'; stop = False   # тейп-стоп занимает последнюю долю куплета сам
        # чаще филл и короткий провал кика/808
        PT = PATS[secpat[si]]
        pitch = shift + (semis(A['key'], M['key']) if M is not A else 0)
        mf = os.path.abspath(os.path.join(pack_dir, M['files']['mel']))
        it = dict(t=t0, d=nb * BAR, v=sec['mel'], rate=bpm / M['bpm'], pp=True, pitch=pitch, fi=(T if sec['name'] == 'intro' else .01), fo=(nb * BAR * .8 if sec['name'] == 'outro' else .02), loop=True, off=(R.choice([0, 0, 4 * 4 * (60 / M['bpm'])]) if sec['name'] != 'hook' else 0))
        if stop: it['d'] -= 2 * T   # мелодия тоже замолкает на последние 2 доли перед хуком
        if trn == 'stutter':   # заикание мелодии: последняя доля перед хуком — 4 повтора первой шестнадцатой петли, громче к удару
            it['d'] -= T
            for q in range(4):
                md.setdefault(mf, []).append(dict(t=t0 + nb * BAR - T + q * S16, d=S16 * .92, v=sec['mel'] * (.6 + .15 * q), rate=it['rate'], pp=True, pitch=pitch, fi=.002, fo=.012, loop=False, off=it.get('off', 0)))
        md.setdefault(mf, []).append(it)
        # ---- развитие: окна «зов-ответ» (мелодия зовёт 2 доли — отвечает вторая партия или 808), обратный хвост мелодии перед хуком ----
        rb = {}
        if resp and nb >= 4 and (sec['name'] == 'hook' or (sec['name'] == 'verse' and nv_seen >= 2)):
            last_h = sec['name'] == 'hook' and nh == n_hooks - 1
            for b_ in range(nb):
                if b_ == nb - 1 and nxt == 'hook': continue
                if b_ % 2 == 1: rb[b_] = (2, 2)
                elif last_h and b_ % 4 == 2: rb[b_] = (3, 1)
            dev['resp_bars'] += len(rb)
            if si == fxp.get('tape'): rb = {k_: v_ for k_, v_ in rb.items() if k_ < nb - 1}
            for b_, (s0, ln_) in rb.items(): mcuts.append((t0 + b_ * BAR + s0 * T, t0 + b_ * BAR + (s0 + ln_) * T))
            if resp == 'mel2':
                mf2 = os.path.abspath(os.path.join(pack_dir, p2['files']['mel'])); rt2 = bpm / p2['bpm']; pt2 = shift + semis(A['key'], p2['key']); ds2 = sf.info(mf2).duration; dev['p2_pitch'] = pt2
                for b_, (s0, ln_) in rb.items():
                    tw = t0 + b_ * BAR + s0 * T
                    m2.setdefault(mf2, []).append(dict(t=tw, d=ln_ * T, v=(1.0 if sec['name'] == 'hook' else .85), rate=rt2, pp=True, pitch=pt2, fi=.015, fo=.05, loop=False, off=((b_ * BAR + s0 * T) * rt2) % ds2))
        secrb[si] = rb
        if rev_on and nxt == 'hook' and trn != 'stutter' and si != fxp.get('tape') and dev['rev'] < 2 and nb >= 4:   # обратный хвост: первые 2 доли петли хука задом наперёд въезжают в удар хука
            try:
                xr, srr = sf.read(mf, always_2d=True); sg = xr[:int(2 * T * it['rate'] * srr)][::-1]
                if len(sg) > int(.5 * srr):
                    rp_ = os.path.join(os.path.dirname(os.path.abspath(out_wav)) or '.', 'fx_revmel_%d_%d.wav' % (seed, si)); sf.write(rp_, np.ascontiguousarray(sg), srr)
                    rev_tr.append(dict(name='mel2', kind='audio', file=rp_, lvl=LVL['mel2'] + 2, pan=0, items=[dict(t=t0 + nb * BAR - 2 * T, d=len(sg) / srr / it['rate'], v=.9, rate=it['rate'], pp=True, pitch=pitch, off=0, fi=T * 1.6, fo=.01, loop=False)]))
                    dev['rev'] += 1; fxev.append('reverse_mel@%.1fs' % (t0 + nb * BAR - 2 * T))
            except Exception: pass
        if si == fxp.get('tape'):   # tape stop: последняя доля куплета — мелодия 4 короткими кусками с убывающей скоростью, барабаны на этой доле выкинуты
            te = t0 + nb * BAR; ds_m = sf.info(mf).duration; it['d'] -= T; o = (it.get('off', 0) + (te - T - t0) * it['rate']) % ds_m
            for q, fr in enumerate((.8, .6, .45, .3)):
                rt = it['rate'] * fr; md.setdefault(mf, []).append(dict(t=te - T + q * T / 4, d=T / 4, v=sec['mel'] * (.95 - .12 * q), rate=rt, pp=False, pitch=pitch, fi=.002, fo=.015, loop=False, off=o % ds_m)); o += rt * T / 4
            tape_win = (te - T, te); fxev.append('tape_stop@%.1fs' % (te - T))
        if si == fxp.get('glitch') and nb >= 4:   # glitch gate: один такт хука режется на 1/32, каждый 2-й/3-й кусок выброшен
            gb = RF.randint(1, nb - 2); m_ = RF.choice([2, 3]); g0 = t0 + gb * BAR; w_ = BAR / 32
            gcuts += [(g0 + j * w_, g0 + (j + 1) * w_) for j in range(32) if j % m_ == m_ - 1]; fxev.append('glitch_gate@%.1fs/%d' % (g0, m_))
        if genre in ('rage', 'phonk') and sec['name'] == 'hook' and not (sec['layer'] and len(MEL) > 1):   # рейдж/фонк: мелодия на хуке ярче — та же петля октавой выше поверх
            lay.append((mf, dict(t=t0, d=it['d'], v=.42, rate=it['rate'], pp=True, pitch=pitch + 12, fi=.05, fo=.05, loop=True, off=it.get('off', 0))))
        if sec['layer'] and len(MEL) > 1:   # слой: вторая петля тихо поверх на большом хуке
            lay.append((mf, dict(t=t0, d=it['d'], v=.4, rate=it['rate'], pp=True, pitch=pitch + 12, fi=.05, fo=.05, loop=True, off=it.get('off', 0))))
        if sec['drums'] in ('full', 'light') and drums == 'loop':
            dl.append(dict(t=t0, d=nb * BAR, v=1.0 if sec['name'] == 'hook' else .9, rate=rateB, pp=True, fi=.003, fo=.02, loop=True))
        if use_bassloop and sec['b808']:
            bl.append(dict(t=t0, d=nb * BAR, v=1.0, rate=bpm / A['bpm'], pp=True, pitch=shift, fi=.005, fo=.02, loop=True))
        # переход перед хуком: райзер на 2 такта + дроп барабанов; удар на 1-й доле хука
        if sec['name'] == 'hook':
            nh += 1
            if 'ohat' in kit: hit('ohat', t0, .9)
        if sec['name'] in ('hook', 'verse') and 'crash' in kit: hit('crash', t0, .8)
        if sec['drums'] in ('full', 'light', 'kick', 'hats') and drums == 'kit':
            for b in range(nb):
                lb = b % 8; tb = t0 + b * BAR; last = b == nb - 1; pre = nxt == 'hook' and b >= nb - 2
                phrase_end = (b % 4 == 3) or last
                fill = phrase_end and sec['drums'] in ('full', 'light') and (last or R.random() < .55)
                drop = pre and b == nb - 1 and stop; d808 = pre and b == nb - 1 and trn == 'drop808'   # последний такт перед хуком: стоп-тайм — бит замолкает на 2 доли, потом удар хука
                kicks = [(i % 16, v) for i, v in PT['k'] if i // 16 == lb]; sns = [(i % 16, v) for i, v in PT['s'] if i // 16 == lb]
                if PT['gen']: hh = [(x[0] % 32, x[1], x[2]) for x in PT['h'] if int(x[0] // 32) == lb]
                else: hh = [(i % 32, v, 1.0) for i, v in HAT[sec['hv'] if sec['hv'] in HAT else 'A'] if i // 32 == lb]
                if sec['hv'] == 'sparse': hh = [x for x in hh if x[0] % 4 == 0 or R.random() < .35]
                if sec['hv'] == 'roll' and b % 2 == 1 and not PT['gen']: hh += [(j, .5 + .4 * (j - 24) / 8, 1.0) for j in range(24, 32) if R.random() < .85]
                if sec['drums'] == 'kick': sns = []; hh = []
                if sec['drums'] == 'hats': kicks = []; sns = []
                if sec['drums'] == 'light': sns = [x for x in sns]; kicks = [x for x in kicks if x[0] % 16 < 12 or R.random() < .5]
                if fill:
                    kind = R.choice(['roll', 'double', 'hatroll'])
                    kicks = [x for x in kicks if x[0] < 12]
                    if kind == 'roll': sns = [x for x in sns if x[0] < 12] + [(s, .55 + .15 * (s - 12)) for s in (12, 13, 14, 15)]
                    elif kind == 'double': sns = [x for x in sns if x[0] < 8] + [(s, .7 + .05 * k_) for k_, s in enumerate((8, 10, 12, 13, 14, 15))]
                    else: hh = [x for x in hh if x[0] < 16] + [(j, .45 + .5 * (j - 16) / 16, 1.0 + .2 * (j - 16) / 16) for j in range(16, 32)]
                if fill and 'perc' in kit and R2.random() < .55:   # филл: перкуссия 1/16 нарастает на последней доле такта
                    for q_, st_ in enumerate((12, 13, 14, 15)): hit('perc', tb + st_ * S16, .5 + .12 * q_)
                    dev['extra_perc'] += 1
                if b > 0 and b % 4 == 0 and sec['drums'] in ('full', 'light') and 'crash' in kit and (sec['name'] == 'hook' or (sec['name'] == 'verse' and nv_seen >= 2 and b % 8 == 0)): hit('crash', tb, .5 if sec['name'] == 'hook' else .35)   # граница фраз
                if nxt == 'hook' and b >= nb - 4 and sec['drums'] in ('full', 'light') and 'perc' in kit and not perc_on and not drop and nb >= 4:   # перкуссия густеет к хуку
                    q_ = b - (nb - 4); dev['ramps'] += 1
                    for st_ in ([6, 14], [4, 10, 14], [2, 6, 10, 14], [2, 4, 6, 10, 12, 14])[q_]:
                        if all(st_ != x[0] for x in sns): hit('perc', tb + st_ * S16, .42 + .08 * q_)
                if d808: kicks = [x for x in kicks if x[0] < 8]
                if drop: kicks = [x for x in kicks if x[0] < 8]; sns = [x for x in sns if x[0] < 8]; hh = [x for x in hh if x[0] < 16]
                if sec['name'] == 'hook' and R.random() < .3 and not drop:   # призрачный кик в хуке
                    g = R.choice([3, 6, 7, 11, 14]);
                    if all(x[0] != g for x in sns + kicks): kicks.append((g, .65))
                for i, v in kicks:
                    hit('kick', tb + i * S16 + (sw if i % 2 and i not in (0, 4, 8, 12) else 0), v * R.uniform(.92, 1.05))
                for i, v in sns: hit('snare', tb + i * S16 + R.uniform(-.002, .004), v * R.uniform(.9, 1.0))
                if (sec['name'] == 'hook' or (sec['name'] == 'verse' and nv_seen >= 2)) and 'clap' in kit: [hit('clap', tb + i * S16 + .004, v * (.8 if sec['name'] == 'hook' else .5)) for i, v in sns]
                pp_ = perc_pat if b % 2 == 0 else [(i + 3) % 16 for i in perc_pat]   # нечётные такты: рисунок перкуссии сдвинут — меньше «копипасты»
                if perc_on and 'perc' in kit and not drop: [hit('perc', tb + i * S16, R.uniform(.55, .85)) for i in pp_ if all(i != x[0] for x in sns)]
                if perc_on and 'perc' in kit and not drop and sec['name'] == 'hook' and nh == n_hooks:   # последний хук: перкуссия удваивается на +8 шестнадцатых
                    [hit('perc', tb + ((i + 8) % 16) * S16, R.uniform(.5, .8)) for i in perc_pat if all(((i + 8) % 16) != x[0] for x in sns)]
                if b % 4 == 3 and not fill and not drop and sec['name'] in ('verse', 'break'): hh = [x for x in hh if x[0] < 22 or x[0] % 4 == 0]   # раз в 4 такта хэты «дышат»: последняя доля реже
                for j, v, hr in hh:
                    tt = tb + (j / 2) * S16 + (sw if (j // 2) % 2 and j % 2 == 0 else 0) + R.uniform(-.004, .004)
                    hit('hat', tt, (.55 + .45 * v) * R.uniform(.82, 1.0) * (.85 if sec['drums'] == 'light' else 1), None, hr)
                if sec['name'] == 'hook' and 'ohat' in kit and b % 2 == 1 and R.random() < .35 and not fill: hit('ohat', tb + 14 * S16, .7)
                if sec['b808'] and not use_bassloop and sec['drums'] != 'hats':
                    src8 = PT['n8'] if PT['gen'] else N808; rbb = secrb.get(si, {}).get(b)
                    if sec['name'] == 'hook' and hook808:   # хук: другой рисунок 808 — по киками паттерна + подхваты (на 2-м и последнем хуке гуще)
                        src8 = list(n8k(PT)); hi_ = nh - 1; occ = {x[0] for x in src8 if x[0] // 16 == lb}
                        for st_ in ([14] if b % 2 == 1 else []) + ([6] if hi_ > 0 and b % 2 == 0 else []):
                            if not any(abs(lb * 16 + st_ - o_) <= 1 for o_ in occ): src8.append([lb * 16 + st_, 2, pa[lb * 16 + st_]])
                    for i, ln, m in src8:
                        if i // 16 != lb: continue
                        if rbb and resp == '808' and i % 16 >= rbb[0] * 4: continue   # окно ответа: 808 тут играет свой ответ
                        m += shift
                        while m > 50: m -= 12
                        while m < 28: m += 12
                        if (fill and i % 16 >= 12) or ((drop or d808) and i % 16 >= 8): continue
                        if sec['name'] == 'hook' and b % 4 == 3 and R.random() < .25 and m + 12 <= 52: m += 12   # октавный «поп» в хуке
                        r8 = 440 * 2 ** ((m - 69) / 12) / hz8; d = min(d8 / r8, ln * S16 + .04)
                        hit('808', tb + (i % 16) * S16, 1.0, d, r8)
                    if rbb and resp == '808' and not drop and not d808:   # 808 отвечает мелодии в окне: 2–3 ноты по тональности трека
                        iv_ = R2.choice([(0, 0), (0, 7), (third, 7), (0, 12), (7, 5)]); st0 = rbb[0] * 4; m0 = f8(pa[lb * 16 + st0])
                        for st_, ln_, dv_ in ((st0, 2, 0), (st0 + 2, 3, iv_[0]), (st0 + 5, 3, iv_[1])):
                            if st_ >= 15: continue
                            mm = m0 + dv_
                            while mm > 52: mm -= 12
                            r8_ = 440 * 2 ** ((mm - 69) / 12) / hz8; hit('808', tb + st_ * S16, .95, min(d8 / r8_, ln_ * S16 + .04), r8_)
        bar0 += nb
    if tape_win:
        ws, we = tape_win
        for nm_ in [n for n in ('kick', 'snare', 'hat', 'ohat', '808', 'clap', 'perc', 'crash') if n in tr]: tr[nm_] = [x for x in tr[nm_] if not (ws - 1e-4 <= x['t'] < we)]
        for L_ in (dl, bl):
            for x in L_:
                if x['t'] < ws < x['t'] + x['d']: x['d'] = ws - x['t']
    total = bar0 * BAR + 2.5
    adj = {}   # уровни по подсказке
    if 'bass' in pm['tags']: adj.update({'808': 3, 'kick': 1.5})
    if 'bright' in pm['tags'] or 'bell' in pm['tags']: adj['mel'] = 1.5
    if pm['dens'] == 'soft': adj.update({'hat': -2, 'snare': -1.5})
    tracks = []
    for name in ['kick', 'snare', 'hat', 'ohat', '808', 'clap', 'perc', 'crash']:
        if name in tr and name in kit:
            tracks.append(dict(name=name, kind='audio', file=f(name), items=tr[name], lvl=LVL[name] + adj.get(name, 0) + R.uniform(-1.2, 1.2), pan={'hat': R.choice([.08, .15, -.1]), 'ohat': R.choice([-.15, .2]), 'perc': R.choice([-.45, .45]), 'crash': R.choice([-.2, .2])}.get(name, 0)))
    byfile = mels
    for fn, items in byfile.items():   # каждая петля — своя дорожка (разные файлы), обработка одна ('mel')
        tracks.append(dict(name='mel', kind='audio', file=fn, items=items, lvl=LVL['mel'] + adj.get('mel', 0) + R.uniform(-1.5, 1.0), pan=0))
    for fn, items in mels_lp.items(): tracks.append(dict(name='mel', kind='audio', file=fn, items=items, lvl=LVL['mel'] + R.uniform(-1.5, 1.0), pan=0, lp=True))
    for fn, its in m2.items(): tracks.append(dict(name='mel2', kind='audio', file=fn, items=its, lvl=LVL['mel2'] + 4, pan=R2.choice([-.25, .25])))
    tracks += rev_tr
    for fn, it in lay: tracks.append(dict(name='mel2', kind='audio', file=fn, items=[it], lvl=LVL['mel2'], pan=R.choice([-.35, .35])))
    if dl: tracks.append(dict(name='drumloop', kind='audio', file=os.path.abspath(os.path.join(pack_dir, B['files']['drums'])), items=dl, lvl=LVL['drumloop'], pan=0))
    if use_bassloop and bl: tracks.append(dict(name='bassloop', kind='audio', file=os.path.abspath(os.path.join(pack_dir, A['files']['bass'])), items=bl, lvl=LVL['bassloop'], pan=0))
    for nm in ('riser', 'impact'):
        its = [dict(t=t_, d=d_, v=1.0, rate=1.0, fi=.02, fo=.02) for k_, t_, d_ in fxi if k_ == nm]
        if its: tracks.append(dict(name='fx', kind='audio', file=fxw[nm], items=its, lvl=LVL['fx'] + (3 if nm == 'impact' else 0), pan=0))
    duck = []
    if vox:   # вокал по секциям (интро/аутро — тишина), второй хук — с октавным дублем; копия на хуках идёт лишь на плейт-реверб
        vd = sf.info(vox).duration; dur = min(vd, total - .5)
        # фразы голоса (между паузами ≥ .25 с); в секции берём ЦЕЛЫЕ фразы, чей старт попал в окно секции (с заходом до такта назад) — никаких обрывов; в куплетах иногда пропускаем фразу, чтобы голос дышал
        xv, _sr = sf.read(vox, always_2d=True); W_ = int(.03 * _sr); ev = np.sqrt(np.convolve(xv.mean(1) ** 2, np.ones(W_) / W_, 'same')); H = int(.02 * _sr)
        ev = ev[:len(ev) // H * H].reshape(-1, H).mean(1); on_ = ev > max(ev.max() * .05, 1e-5); ph = []; i = 0; n_ = len(on_)
        # «сайдчейн»: когда голос поёт, 808 проседает на ~3.5 дБ, кик на ~1.5 дБ — бахи не перекрывают голос
        loud_ = ev > max(ev.max() * .12, 1e-5)
        for t in tracks:
            if t['name'] in ('808', 'kick', 'perc', 'clap', 'hat', 'crash'):
                for it in t['items']:
                    a_, b_ = int(it['t'] / .02), int((it['t'] + min(it.get('d', .3), .4)) / .02) + 1
                    if a_ < len(loud_) and loud_[a_:b_].any(): it['v'] = it.get('v', 1.0) * {'808': .67, 'kick': .84, 'perc': .75, 'clap': .85, 'hat': .9, 'crash': .8}[t['name']]
        while i < n_:
            if on_[i]:
                j = i; gap = 0
                while j < n_ and gap < 13: gap = 0 if on_[j] else gap + 1; j += 1
                ph.append((i * .02, (j - gap) * .02)); i = j
            else: i += 1
        # ACE поёт почти без пауз ≥ .26 с → одна «фраза» тянется через несколько секций и попадает лишь в первую. Режем такие фразы на границах вокальных секций
        # в самом тихом месте рядом с границей; кусок звука на стыке общий (перекрытие 2×.04 с с зеркальными фейдами — сумма = исходный сигнал, провала нет)
        evs = np.convolve(ev, np.ones(5) / 5, 'same'); phf = []; bnds = sorted(set([t_ for t_, d_, nm in vitems] + [t_ + d_ for t_, d_, nm in vitems]))
        for p0, p1 in ph:
            pcs = []; a0 = p0
            for b_ in bnds:
                if not (p0 + 1.0 < b_ < p1 - 1.0): continue
                lo, hi = max(a0 + .6, b_ - .4 * BAR), min(p1 - .6, b_ + .2 * BAR)
                if hi <= lo: continue
                i0, i1 = int(lo / .02), int(hi / .02) + 1
                if i1 > len(evs) or i1 <= i0: continue
                c_ = (i0 + int(np.argmin(evs[i0:i1]))) * .02; pcs.append(c_); a0 = c_
            ed = [p0] + pcs + [p1]
            for k_ in range(len(ed) - 1): phf.append((ed[k_], ed[k_ + 1], k_ > 0, k_ < len(ed) - 2))
        if len(phf) > len(ph): fxev.append('phrase_split x%d' % (len(phf) - len(ph)))
        ph = [(a, b) for a, b, _, _ in phf]
        for p0, p1 in ph:   # окна пения: мелодия там проседает; паузы голоса ≥ доли — полный уровень
            if duck and p0 - .05 - duck[-1][1] < T: duck[-1][1] = p1 + .1
            else: duck.append([max(0, p0 - .05), p1 + .1])
        RV = random.Random(seed * 31 + 5); vl = []; music_end = total - 2.5 - 1.5 * BAR   # до последних полутора тактов аутро (там идёт затухание)
        for k, (p0, p1, cl_, cr_) in enumerate(phf):   # каждая фраза — в ОДНУ секцию (позднюю из подходящих: заход до такта назад — это затакт следующей секции); раньше фраза у границы попадала в обе и играла дважды
            cand = [(t_, d_, nm) for t_, d_, nm in vitems if t_ - BAR * .5 <= p0 < t_ + d_ - .3]
            if not cand or p1 - p0 < .25: continue
            t_, d_, nm = cand[-1]
            if p1 > music_end + .25: continue   # фраза уходит за конец музыки — её бы обрезало на полуслове; лучше без неё
            t2 = max(0, p0 - (.04 if cl_ else .06)); e2 = min(p1 + (.04 if cr_ else .35), dur)
            vl.append((dict(t=t2, d=e2 - t2, v=1.0 if nm == 'hook' else .85, rate=1.0, off=t2, fi=.08 if (cl_ or p0 > t_ + .3) else .14, fo=.08 if cr_ else (.45 if e2 < dur - .05 else min(2.0, (e2 - t2) * .5))), nm))   # куплет на ~1.5 дБ тише хука
        vfx = []   # доп. айтемы голоса (статтер)
        def free(a, b, skip=None): return not any(x['t'] < b and x['t'] + x['d'] - .3 > a for x, _ in vl if x is not skip)
        if FX_VOX_STUTTER and 'stutter' in fxtypes and vl:   # stutter: последнее слово фразы — 4–8 повторов 1/16, потом фраза идёт дальше
            lastp = []
            for t_, d_, nm in vitems:
                inn = [x for x, _ in vl if t_ - BAR * .5 <= x['t'] < t_ + d_]
                if inn: lastp.append(max(inn, key=lambda z: z['t']))
            RF.shuffle(lastp)
            for x in lastp:
                p1 = x['t'] + x['d'] - .35; ok = False
                if x['d'] < .8 or p1 > music_end - 1: continue
                nxs = [y['t'] for y, _ in vl if y['t'] > x['t'] + 1e-6]; nx = min(nxs) if nxs else 1e9; n_ = RF.randint(4, 8)
                while n_ >= 4 and p1 - S16 + n_ * S16 + .35 > nx - .03: n_ -= 1
                if n_ < 4: continue
                tail = dict(x, t=p1 - S16 + n_ * S16, d=.35, off=p1, fi=.004); x['d'] = p1 - S16 - x['t']; x['fo'] = .004
                for k in range(n_): vfx.append(dict(t=p1 - S16 + k * S16, d=S16 * .96, v=x['v'] * (.85 + .15 * k / n_), rate=1.0, off=p1 - S16, fi=.002, fo=.008))
                vfx.append(tail); fxev.append('stutter@%.1fs x%d' % (p1, n_)); break
        tracks.append(dict(name='vox', kind='audio', file=os.path.abspath(vox), items=[x for x, _ in vl] + vfx, lvl=0, vol=voxvol, pan=0))
        if 'reverse' in fxtypes:   # reverse swell: доля голоса задом наперёд (numpy-файл), нарастает и упирается в первую фразу хука
            for t_, d_ in RF.sample(hooks, len(hooks)):
                h1 = [x for x, nm in vl if nm == 'hook' and t_ - BAR * .5 <= x['t'] < t_ + d_]
                if not h1: continue
                x = min(h1, key=lambda z: z['t']); a = x['t'] - T
                if a < 0 or not free(a, x['t'] - .02): continue
                o0 = int((x['t'] + .06) * _sr); seg = xv[o0:o0 + int(T * _sr)][::-1]
                if len(seg) < int(T * _sr * .8): continue
                rp = os.path.join(os.path.dirname(os.path.abspath(out_wav)) or '.', 'fx_rev_%d.wav' % seed); sf.write(rp, np.ascontiguousarray(seg), _sr)
                tracks.append(dict(name='voxstk', kind='audio', file=rp, lvl=0, vol=voxvol - 4, pan=0, items=[dict(t=a, d=len(seg) / _sr, v=1.0, rate=1.0, off=0, fi=len(seg) / _sr * .95, fo=.004)]))
                fxev.append('reverse_swell@%.1fs' % a); break
        if 'adlib' in fxtypes:   # vocal chop adlib: кусочек голоса +7/+12, −10 дБ, панорама ±0.7, 2–4 раза на хуках после фраз
            hp = [x for x, nm in vl if nm == 'hook']; RF.shuffle(hp); ad = {-.7: [], .7: []}; na = RF.randint(2, 4); cnt = 0
            for x in hp:
                if cnt >= na: break
                p1 = x['t'] + x['d'] - .35; dd = RF.uniform(T / 8, T / 4); a = p1 + .1
                if p1 - x['t'] < .6 or not free(a - .02, a + dd + .1, x): continue
                if any(y['t'] > x['t'] + 1e-6 and y['t'] < a + dd + .1 for y, _ in vl): continue
                sd = RF.choice([-.7, .7]); ad[sd].append(dict(t=a, d=dd, v=1.0, rate=1.0, off=x['t'] + RF.uniform(.15, max(.2, p1 - x['t'] - dd - .05)), pitch=RF.choice([7, 12]), pp=False, fi=.003, fo=.03)); cnt += 1
            for sd, its in ad.items():
                if its: tracks.append(dict(name='voxstk', kind='audio', file=os.path.abspath(vox), lvl=0, vol=voxvol - 10, pan=sd, items=its))
            if cnt: fxev.append('adlib_chops x%d' % cnt)
        # «выброс» в эхо: хвост последнего слова каждой вокальной секции уходит в дилей и плейт и звенит через переход (обрыв голоса ACE не слышен как срез)
        thr_ = []
        for t_, d_, nm in vitems:
            inn = [x for x, _ in vl if t_ - BAR * .5 <= x['t'] < t_ + d_]
            if inn:
                x = max(inn, key=lambda z: z['t'] + z['d']); e = x['t'] + x['d']; a = max(x['t'], e - .7)
                thr_.append(dict(t=a, d=e - a, v=1.0, rate=1.0, off=x['off'] + (a - x['t']), fi=.15, fo=.08))
        if thr_: tracks.append(dict(name='voxthrow', kind='audio', file=os.path.abspath(vox), nomain=True, lvl=0, vol=voxvol, pan=0, items=thr_))
        # копия-плейт voxhook (мокрый хвост на хуках) убрана: давала «хоровой» ореол
        hv_ = [x for x, nm in vl if nm == 'hook' and hooks and x['t'] >= hooks[-1][0] - BAR * .5]   # октавный дубль голоса — на последнем хуке
        # стак на хуках: ОДИН тихий дубль строго как главный дубль (без расстройки, панорамы и задержки) — только плотность, не хор
        hk_ph = [x for x, nm in vl if nm == 'hook']
        if hk_ph: tracks.append(dict(name='voxstk', kind='audio', file=os.path.abspath(vox), lvl=0, vol=voxvol - 9, pan=0, items=[dict(x, v=1.0, fi=.01) for x in hk_ph]))
        # хвост фразы куплета: последнее слово (~0.5 с) дублируется тихо (−12 дБ), панорама ±0.6 по очереди
        vv_ = [x for x, nm in vl if nm != 'hook'] if FX_VERSE_TAIL else []
        if vv_:
            for side in (-1, 1):
                its = []
                for j, x in enumerate(vv_):
                    if (j % 2 == 0) != (side < 0): continue
                    e = x['t'] + x['d']; a = max(x['t'], e - .5)
                    its.append(dict(t=a + .012, d=e - a, v=1.0, rate=1.0, off=x['off'] + (a - x['t']), fi=.05, fo=.15))
                if its: tracks.append(dict(name='voxstk', kind='audio', file=os.path.abspath(vox), lvl=0, vol=voxvol - 12, pan=side * .6, items=its))
        # хуки: третий слой октавой ниже (−14 дБ, центр) для плотности
        if FX_OCT_DOWN and hk_ph: tracks.append(dict(name='voxstk', kind='audio', file=os.path.abspath(vox), lvl=0, vol=voxvol - 14, pan=0,
                                      items=[dict(x, t=x['t'] + .012, v=1.0, pitch=-12, fi=.06) for x in hk_ph]))
    chops = []   # хуки: на последней доле каждого второго такта (кроме последнего) мелодия — 8 повторов 1/8 доли
    for t_, d_ in (hooks if FX_CHOPS else []):
        for b in range(1, int(round(d_ / BAR)) - 1, 2): chops.append((t_ + b * BAR + 3 * T, t_ + b * BAR + 4 * T))
    for t in tracks:   # мелодия: проседание под голосом и чопы на хуках
        if t['name'] not in ('mel', 'mel2'): continue
        ds_ = sf.info(t['file']).duration; new = []
        for it in t['items']: new += mel_split(it, ds_, chops if t['name'] == 'mel' else [], duck, T, (chops if t['name'] == 'mel2' else mcuts) + gcuts)
        t['items'] = new
    for t in tracks:   # фейдер: RMS звучащей части → целевая громкость
        if t['name'] in ('vox', 'voxhook', 'voxdbl', 'voxstk', 'voxthrow'): continue
        r = arms(t['file'], None if t['name'] in ('mel', 'mel2', 'bassloop', 'drumloop', 'fx') else .35)
        t['vol'] = float(np.clip(t['lvl'] - 20 * np.log10(r + 1e-9), -40, 18))
    if secgain:   # энергетическая кривая формы: поправка громкости бита по секциям (дБ, из замера первого рендера)
        ed = np.cumsum([0] + [x['bars'] for x in FM]) * BAR
        for t in tracks:
            if t['name'] in ('vox', 'voxhook', 'voxdbl', 'voxstk', 'voxthrow'): continue
            for it in t['items']:
                i = int(np.clip(np.searchsorted(ed, it['t'] + 1e-3, 'right') - 1, 0, len(FM) - 1)); it['v'] = it.get('v', 1.0) * 10 ** (secgain[i] / 20)
    struct = ' '.join('%s%d%s' % (x['name'][0] + ('H' if x['name'] == 'hook' else ''), x['bars'], '+' if x['layer'] else '') for x in FM)
    info = dict(mel_gen=list(CTX.get('mel_log') or []), drums=drums, genre=genre, A=A['id'], B=B['id'], mels=[m_['id'] for m_ in MEL], bpm=bpm, key=A['key'] + ' ' + A['mode'], shift=shift, swing=round(sw / S16, 2), form=struct, kit={c: kit[c]['f'] for c in kit}, bassloop=use_bassloop, fx_events=fxev, dev=dict(dev, publish_safe=psafe, publish_safe_src=psf, **({'publish_safe_fallback': True} if psf == 'publish_safe_fallback' else {})), pool=len(pool), loops_in_genre=len(L), recent_avoided=sorted(b_ for b_ in {base(A)} | {base(m_) for m_ in MEL} if b_ in rec_b),
                prompt_match=dict(pm, A_feat={k_: round(v_, 3) for k_, v_ in (fts.get(A['id']) or {}).items()}, A_mode=A['mode'], A_key=A['key'], A_tag_score=round(tag_score(tags, fts.get(A['id']), stt), 2) if stt else None,
                                  drums_dens=pm['dens'], lvl_adj=adj, effects=[e_ for e_ in (('bpm x%.2f' % pm['bpm_mul']) if pm['bpm_mul'] != 1 else '', ('loops by tags: ' + '/'.join(tags)) if tags else '', ('mode pref ' + pm['mode']) if pm['mode'] else '', ('drum density ' + pm['dens']) if pm['dens'] else '', ('levels ' + str(adj)) if adj else '') if e_]))
    try:   # TS_FX_OFF=1 — без каталога (стоковая цепочка, для сравнения); каталог FX Reaper: план по сиду/жанру/подсказке (см. fxplan.py); в info — fx_chain
        import fxplan
        if os.environ.get('TS_FX_OFF'): raise RuntimeError('TS_FX_OFF')
        FXP = fxplan.plan(genre, seed, pm.get('text', ''), tags, bpm, bool(vox)); info['fx_chain'] = fxplan.summary(FXP)
    except Exception as e: FXP = None; info['fx_chain'] = dict(error=str(e)[:120])
    return dict(genre=genre, bpm=bpm, total=total, out=out_wav, tracks=tracks, info=info, fx=FXP,
                drive=R.choice([.2, .3, .45, .6]) if genre not in ('rage', 'phonk') else R.choice([.6, .7, .85]), loud={'rage': -7, 'phonk': -7, 'drill': -8}.get(genre, -9), vox=bool(vox), q=round(60 / bpm, 5),
                sections=[(x['name'], x['bars']) for x in FM])


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--pack', required=True); ap.add_argument('--genre', default='auto'); ap.add_argument('--seed', type=int, default=3)
    ap.add_argument('--smp', default='app/smp'); ap.add_argument('--wav', required=True); ap.add_argument('--lua', required=True); ap.add_argument('--drums', default='kit'); ap.add_argument('--vox'); ap.add_argument('--voxvol', type=float, default=0.0); ap.add_argument('--info'); ap.add_argument('--solo')
    a = ap.parse_args(); Rp = build(a.pack, a.genre, a.seed, a.smp, a.wav, a.drums, a.vox, a.voxvol)
    if a.solo:   # замер: оставить только вокальные дорожки (vox) или только бит (beat)
        Rp['tracks'] = [t for t in Rp['tracks'] if (t['name'] in ('vox', 'voxhook', 'voxdbl', 'voxstk', 'voxthrow')) == (a.solo == 'vox')]
    open(a.lua, 'w').write('return ' + to_lua(Rp) + '\n')
    if a.info: json.dump(dict(bpm=Rp['bpm'], total=Rp['total'], info=Rp['info']), open(a.info, 'w'))
    print('пак → Reaper:', json.dumps(Rp['info'], ensure_ascii=False), 'дорожки:', [(t['name'], len(t['items'])) for t in Rp['tracks']])
