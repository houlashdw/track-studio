"""План FX-цепочек трека (сервер Reaper): каталог плагинов и сидовый выбор по жанру/подсказке.
Каталог: JSFX комплекта Reaper, свои ts_* (server/reaper/jsfx, MIT) и свободные VST3/CLAP (tools/plug/install_plugins.sh).
plan(genre, seed, text, tags, bpm) → dict для build.lua (P.fx) и info.json (fx_chain). Выбор детерминирован по сиду.
Голосовая цепочка сюда не входит (вокал остаётся чистым)."""
import random, re

CATALOG = {   # id → (описание, лицензия)
    'ts_dist':   ('TS Bright Distortion: низ чистый, верх яркий, 5 режимов, выравнивание уровня', 'свой, MIT'),
    'ts_crush':  ('TS Crush: бит-глубина, понижение частоты, глитч-всплески по сетке темпа', 'свой, MIT'),
    'ts_sweep':  ('TS Filter Sweep: LP/HP/BP с ЛФО по темпу', 'свой, MIT'),
    'ts_trans':  ('TS Transient Shaper', 'свой, MIT'),
    'js_sat':    ('JS: Saturation (loser)', 'комплект Reaper'),
    'js_exc':    ('JS: Exciter (Stillwell)', 'комплект Reaper'),
    'js_ring':   ('JS: Ring Modulator (Liteon)', 'комплект Reaper'),
    'js_width':  ('JS: Stereo Width (Stillwell)', 'комплект Reaper'),
    'js_chorus': ('JS: Chorus / Flanger / 4-Tap Phaser', 'комплект Reaper'),
    'lsp_mod':   ('LSP Chorus / Flanger / Phaser (CLAP)', 'LGPL-3.0, apt lsp-plugins-clap'),
    'df_rev':    ('Dragonfly Hall / Room / Plate Reverb (VST3)', 'GPL-3.0, michaelwillis/dragonfly-reverb 3.2.10'),
    'aw_gal':    ('Airwindows Consolidated (Galactic, шимер-ревер) (VST3)', 'MIT (Airwindows) / GPL-3 (сборка), baconpaul/airwin2rack'),
}
WORDS = dict(
    dirty=r'distort|dirty|crunch|grit|overdrive|fuzz|дисторш|искаж|грязн|перегруз|жёстк|жестк|aggress|harsh',
    crush=r'bit ?crush|crush|8-?bit|glitch|decimat|биткраш|глитч|рубл',
    bright=r'bright|ярк|crisp|sparkl|presence|присутств|\bair\b',
    clean=r'clean|чисто|чистый|\bclear\b',
    lofi=r'lo-?fi|лоу-?фай|cassette|кассет|vinyl|винил|\btape\b|лент',
    wide=r'\bwide\b|stereo|широк|стерео',
    space=r'reverb|hall|cathedral|space|dream|ambient|ревер|простор|эмбиент|shimmer|шимер',
    swirl=r'phaser|flanger|chorus|trippy|psyched|swirl|фейзер|флэнжер|хорус|психодел',
    sweep=r'sweep|filter|фильтр|свип|wobble|вобл')
BASE = dict(rage=(.8, .25), phonk=(.75, .2), drill=(.55, .2), trap=(.45, .25), plugg=(.3, .3))   # (дисторшн, биткраш)
DRUMS = ('kick', 'snare', 'clap', 'hat', 'ohat', 'perc', 'crash', 'drumloop')
MELO = ('mel', 'mel2', 'melody', 'pad', 'bassloop')


def _pick(R, items):   # items: [(вес, значение)]
    items = [(w, v) for w, v in items if w > 0]
    tot = sum(w for w, _ in items); x = R.random() * tot
    for w, v in items:
        x -= w
        if x <= 0: return v
    return items[-1][1]


def plan(genre, seed, text='', tags=(), bpm=140, vox=False):
    R = random.Random(seed * 977 + 31); t = (text or '').lower(); w = {k: bool(re.search(rx, t)) for k, rx in WORDS.items()}
    dist, crush = BASE.get(genre, (.45, .25)); tags = list(tags or [])
    if w['dirty'] or 'hard' in tags: dist = min(1.0, dist + .3)
    if w['crush']: crush = max(crush, .85)
    if w['clean']: dist *= .2; crush *= .15
    if w['lofi']: crush = max(crush, .45)
    brt = w['bright'] or 'bright' in tags
    q = lambda p: R.random() < p
    # «яркий» режим: пресенс/воздух выше, предакцент выше; «чистый»: наоборот
    pres = R.uniform(4, 7) if brt else R.uniform(2, 5); air = R.uniform(3, 6) if brt else R.uniform(1, 4)
    if w['clean']: pres, air = 1.5, 1.5

    def tsdist(mode, drive, low, mix, bite=0.0, pre=None):
        return dict(t='tsdist', mode=int(mode), drive=round(drive, 1), low=int(low), pre=round(pre if pre is not None else R.uniform(2, 5), 1), pres=round(pres, 1), air=round(air, 1), mix=int(mix), trim=0.0, bite=round(bite, 1))

    def tscrush(bits, rate, mix, grid=0, chance=50, jit=0, lp=16000, noise=0):
        return dict(t='tscrush', bits=round(bits, 1), rate=round(rate, 1), mix=int(mix), grid=int(grid), chance=int(chance), jit=int(jit), lp=int(lp), noise=int(noise), gain=0.0)

    dmode = {'rage': [(3, 1), (2, 4), (2, 0), (1, 3)], 'phonk': [(3, 2), (2, 1), (2, 4), (1, 0)], 'drill': [(3, 0), (2, 1), (2, 2)], 'trap': [(3, 0), (2, 2), (1, 1)], 'plugg': [(3, 0), (2, 2), (1, 3)]}.get(genre, [(2, 0), (2, 1), (1, 2)])
    D = {}   # дорожка → список элементов
    def add(name, it):
        if it: D.setdefault(name, []).append(it)
    # --- ударные
    for nm in ('snare', 'clap'):
        if q(dist * .9): add(nm, tsdist(_pick(R, dmode), R.uniform(8, 20) + (6 if w['dirty'] else 0), R.choice([180, 250, 400]), R.randint(35, 70) + (10 if w['dirty'] else 0), bite=R.uniform(0, 4) if brt else 0))
        elif q(crush * .45): add(nm, tscrush(R.uniform(7, 10), R.uniform(2, 4), R.randint(25, 45)))
    for nm in ('hat', 'ohat', 'perc', 'crash'):
        if q(crush * (.75 if nm != 'crash' else .4)): add(nm, tscrush(max(4.5, R.uniform(6, 10) - (2 if w['crush'] else 0)), R.uniform(2, 7) + (3 if w['crush'] else 0), R.randint(35, 75), grid=R.choice([0, 0, 1, 2]) if w['crush'] else R.choice([0, 0, 2]), chance=R.randint(25, 55), jit=R.choice([0, 0, 10, 25])))
        elif q(dist * .5): add(nm, tsdist(_pick(R, dmode), R.uniform(8, 16), 1800, R.randint(30, 60)))
        if nm == 'hat' and q(.25): add(nm, dict(t='tstrans', att=round(R.uniform(2, 6), 1), sus=round(R.uniform(-5, 0), 1)))
    if q(dist * .55): add('kick', tsdist(1, R.uniform(5, 11), R.choice([220, 300, 400]), R.randint(20, 40), pre=1))
    elif q(.35): add('kick', dict(t='tstrans', att=round(R.uniform(2, 5), 1), sus=round(R.uniform(-3, 1), 1)))
    if q(.5): add('drumloop', tsdist(_pick(R, dmode), R.uniform(6, 14), 300, R.randint(25, 50)))
    if q(.3): add('drumloop', dict(t='tstrans', att=round(R.uniform(2, 5), 1), sus=round(R.uniform(-4, 0), 1)))
    # --- 808
    if q(dist * .75): add('808', tsdist(_pick(R, [(3, 2), (2, 0), (1, 4)]), R.uniform(5, 11), R.choice([260, 320, 420]), R.randint(25, 50), pre=1))
    elif q(.25): add('808', dict(t='sat', amt=R.randint(15, 40)))
    # --- мелодические дорожки: 1–2 цвета из набора
    def colors(nm):
        opts = [(1.0 + (2.0 if w['swirl'] else 0) + (1.0 if genre == 'plugg' else 0), 'mod'), (.7 + (2.5 if w['sweep'] else 0), 'sweep'), (.8 + (1.5 if w['lofi'] else 0) + .5 * dist, 'sat'),
                (dist * 1.6, 'dist'), (crush * 1.6, 'crush'), ((.8 + (2.0 if w['wide'] else 0)) if nm in ('mel', 'mel2', 'melody', 'pad') else 0, 'width'),
                (.5 + (1.5 if brt else 0), 'exc'), (.25 if genre in ('plugg', 'phonk') else .1, 'ring')]
        return opts
    for nm in MELO:
        if nm == 'bassloop' and q(.5): continue
        n = 2 if q(.35 + .3 * (w['swirl'] or w['sweep'] or w['crush'])) else 1; used = set()
        for _ in range(n):
            c = _pick(R, [(wt, v) for wt, v in colors(nm) if v not in used]); used.add(c)
            if c == 'mod': add(nm, dict(t='mod', kind=R.choice(['chorus', 'flanger', 'phaser', 'chorus']), rate=round(R.uniform(.15, 1.2), 2), depth=round(R.uniform(.3, .8), 2), mix=R.randint(25, 55)))
            elif c == 'sweep': add(nm, dict(t='tssweep', ft=R.choice([0, 0, 2]), lo=R.choice([200, 300, 500]), hi=R.choice([4000, 6500, 9000]), beats=R.choice([4, 8, 16]), res=round(R.uniform(.8, 2.5), 1), mix=R.randint(55, 100), shape=R.choice([0, 0, 1, 2])))
            elif c == 'sat': add(nm, dict(t='sat', amt=R.randint(15, 45)))
            elif c == 'dist': add(nm, tsdist(_pick(R, dmode), R.uniform(8, 18), 300 if nm != 'bassloop' else 500, R.randint(25, 55), bite=R.uniform(0, 3) if brt else 0))
            elif c == 'crush': add(nm, tscrush(R.uniform(7, 11), R.uniform(2, 5), R.randint(20, 50), grid=R.choice([0, 2, 3]) if w['crush'] else 0, chance=R.randint(20, 40), lp=R.choice([9000, 12000, 16000])))
            elif c == 'width': add(nm, dict(t='width', db=round(R.uniform(2, 6), 1)))
            elif c == 'exc': add(nm, dict(t='exc', mix=R.randint(10, 30), drive=R.randint(20, 45), freq=R.choice([3500, 5000, 7000])))
            elif c == 'ring': add(nm, dict(t='ring', freq=R.randint(25, 55), mix=R.randint(8, 22)))
    # --- шины
    rv = _pick(R, [(3.0 - (1.5 if genre in ('plugg',) else 0), 'rea'), (2 + (3 if w['space'] else 0), 'hall'), (1.6, 'room'), (1.6 + (1 if genre in ('trap', 'drill') else 0), 'plate'), (1 + (3 if (w['space'] or genre == 'plugg') else 0), 'galactic')])
    dl = dict(fb=-round(R.uniform(10, 16), 1), kind='rea')
    if q(crush * .55 + (.2 if w['lofi'] else 0)): dl['post'] = tscrush(R.uniform(7, 10), R.uniform(2, 4), R.randint(60, 100), lp=R.choice([6000, 8000, 11000]))
    elif q(.3): dl['post'] = dict(t='tssweep', ft=0, lo=500, hi=R.choice([5000, 8000]), beats=R.choice([8, 16]), res=1.0, mix=100, shape=0)
    parx = None
    if q(.25 + .6 * dist) or w['dirty']:
        parx = dict(send=-round(R.uniform(12, 18) - (3 if w['dirty'] else 0), 1), hp=R.choice([700, 1000, 1500]), dist=tsdist(1, R.uniform(18, 28), R.choice([900, 1400]), 100, bite=R.uniform(1, 4)))
        if q(crush * .8): parx['crush'] = tscrush(R.uniform(5, 8), R.uniform(3, 8), 100, grid=R.choice([0, 2]), chance=R.randint(25, 50))
    master = None
    if q(.3 + .3 * dist) and not w['clean']: master = _pick(R, [(2, dict(t='sat', amt=R.randint(8, 20))), (1, tsdist(0, R.uniform(3, 6), 250, R.randint(15, 28), pre=1))])
    return dict(words=[k for k, v in w.items() if v], dist=round(dist, 2), crush=round(crush, 2), tracks=D, rv=rv, dl=dl, parx=parx, master=master)


def summary(p):
    """короткая запись плана для info.json: дорожка → [тип(параметры)]"""
    def one(it):
        k = it['t']; keys = {'tsdist': ('mode', 'drive', 'low', 'mix'), 'tscrush': ('bits', 'rate', 'mix', 'grid'), 'tssweep': ('ft', 'lo', 'hi', 'beats'), 'mod': ('kind', 'mix'), 'sat': ('amt',), 'width': ('db',), 'tstrans': ('att', 'sus'), 'exc': ('mix',), 'ring': ('freq', 'mix')}.get(k, ())
        return k + '(' + ','.join('%s=%s' % (a, it[a]) for a in keys if a in it) + ')'
    out = {n: [one(x) for x in v] for n, v in p['tracks'].items()}
    out['_bus'] = dict(reverb=p['rv'], delay=p['dl']['kind'] + ('+' + one(p['dl']['post']) if p['dl'].get('post') else ''), parallel=('%+g dB: ' % p['parx']['send'] + one(p['parx']['dist']) + ('+' + one(p['parx']['crush']) if p['parx'].get('crush') else '')) if p.get('parx') else None, master=one(p['master']) if p.get('master') else None)
    return dict(words=p['words'], dist=p['dist'], crush=p['crush'], chain=out)
