"""Правило-основанный генератор текстов (оригинальных, EN, офлайн): куплеты 4/6 строк на сетке 1/16, хуки с повтором, эд-либы.
gen_verse(themes, n_lines, target_syl, scheme, rng) → [{'w': [слова], 'text', 'n'}]; gen_hook(...). Флаг mild разрешает «damn/hell/devil/crazy»."""
import random, json, os, re
import lex
class _W(dict):
    def __missing__(self, w): n, s_, p = lex.syl_info(w); self[w] = dict(n=n, s=s_, ipa=p); return self[w]
W = _W(json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'words.json'))))
def syl(w): return W[w]['n']
def nsyl(words): return sum(syl(w) for w in words)
def themes_from(prompt, default=('dark', 'night')):
    p = (prompt or '').lower(); out = []
    for t, trig in lex.TRIG.items():
        if any(k in p for k in trig.split()): out.append(t)
    return out or list(default)
# шаблоны по типу концевого слова: ('токены'); токены: {S} подлежащее, {N} сущ., {A} прил., {V} глагол, {Vp} прош., {E} рифма-слово
T = {
 'n': ['{S} {Vp} through the {A} {E}', 'all my {N} in the {E}', 'see the {A} {N} in the {E}', '{S} {V} for the {E}', 'nothing but {A} {E}', 'feel the {E} in my {N}',
       'no {N} no {N} just {E}', 'every {N} got a {E}', '{A} {N} and a {A} {E}', 'cold as the {E}', 'all this {N} turns to {E}', 'my {N} and my {E}', 'got the {N} and the {E}', 'never lose the {E}'],
 'a': ['the whole {N} turned {E}', 'everything feel {E}', 'my {N} so {E}', '{S} stay {E}', 'the {N} gettin {E}', 'got the {N} so {E}', '{B} so {E}', 'every {N} {E}'],
 'v': ['gonna watch it {E}', 'never gonna {E}', "{B} ready to {E}", 'tell the {N} to {E}', 'got the {N} and I {E}', 'every {N} learn to {E}', 'one more {N} to {E}', 'nothing left to {E}'],
 'x': ['{S} {V} it all {E}', 'the {N} comes {E}', 'every {N} gone {E}', '{S} {V} through the {N} {E}', 'let the {N} {V} {E}', 'we {V} it back {E}', 'turn the {N} up {E}'],
}
HOOKT = {'n': ['{A} {E}', 'hold the {E}', 'all I got is {E}', '{N} in the {E}', 'we the {E}'], 'a': ['all I feel is {E}', 'stay {E}', 'we go {E}', '{N} so {E}'],
         'v': ['watch it {E}', 'let it {E}', 'never {E}'], 'x': ['we {V} {E}', 'all {E}', 'run it {E}', 'one more {E}']}
def _pick_fam(themes, rng, exclude=()):
    fam = lex.parse_fam(False)
    sc = {f: sum(1 for w, p, t in l if t & set(themes)) + .3 for f, l in fam.items() if f not in exclude and len(l) >= 4}
    ks = list(sc); return rng.choices(ks, [sc[k] ** 1.5 for k in ks])[0], fam
def _end_word(fam, f, themes, rng, used):
    l = [x for x in fam[f] if x[0] not in used]; w = [(3.0 if x[2] & set(themes) else 1.0) for x in l]
    return rng.choices(l, w)[0] if l else rng.choice(fam[f])
def _openv(themes, rng):
    o = lex.parse_open(); th = [t for t in themes if t in o] or ['dark']; return o, th
def fill(tpl, E, themes, rng, openv):
    o, th = openv; toks = []
    for tk in tpl.split():
        if tk == '{E}': toks.append(E)
        elif tk == '{B}': toks.append(rng.choice(lex.BE))
        elif tk == '{S}': toks.append(rng.choice(lex.SUBJ))
        elif tk == '{N}': toks.append(rng.choice(o[rng.choice(th)]['N']))
        elif tk == '{A}': toks.append(rng.choice(o[rng.choice(th)]['A']))
        elif tk == '{V}': toks.append(rng.choice(o[rng.choice(th)]['V'])[0])
        elif tk == '{Vp}': toks.append(rng.choice(o[rng.choice(th)]['V'])[1])
        else: toks.append(tk)
    return toks
def line(themes, f, fam, target, rng, used, hook=False, tries=60):
    """строка с концом из семьи f, слогов ≈ target (±1)"""
    openv = _openv(themes, rng); best = None
    for _ in range(tries):
        E, pos, _t = _end_word(fam, f, themes, rng, used); pool = (HOOKT if hook else T)[pos]
        toks = fill(rng.choice(pool), E, themes, rng, openv); n = nsyl(toks)
        for _j in range(3):   # добираем слоги вступлением / вставкой второй фразы
            if n >= target - 1 or hook: break
            if rng.random() < .55: toks = rng.choice(lex.LEAD).split() + toks
            else: toks = fill(rng.choice(['{S} {Vp} the {N} and', 'the {A} {N} and', '{S} {V} the {N} and', 'the {N} {Vp} and']), 'x', themes, rng, openv) + toks
            n = nsyl(toks)
        sc = abs(n - target)
        if best is None or sc < best[0]: best = (sc, toks, E)
        if sc == 0: break
    sc, toks, E = best; toks = [t for i, t in enumerate(toks) if i == 0 or t != toks[i - 1]]; used.add(E); return dict(w=toks, text=' '.join(toks), n=nsyl(toks), end=E)
def gen_verse(themes, n_lines=4, target=(10, 12), scheme='AABB', rng=None, used=None, mild=False):
    rng = rng or random.Random(); used = used if used is not None else set(); fa, fam = _pick_fam(themes, rng)
    fb, _ = _pick_fam(themes, rng, exclude=(fa,)); fam = lex.parse_fam(mild); fams = {'A': fa, 'B': fb}
    seq = {'AABB': 'AABB', 'ABAB': 'ABAB', 'AAAA': 'AAAA'}.get(scheme, 'AABB'); out = []
    for i in range(n_lines):
        f = fams[seq[i % 4]]; out.append(line(themes, f, fam, rng.randint(*target), rng, used))
    return out
def gen_hook(themes, rng=None, mild=False, target=(6, 9)):
    """хук 4 строки: A B A B' (A повторяется дословно, B' — варианты), рифма AA"""
    rng = rng or random.Random(); f, fam = _pick_fam(themes, rng); fam = lex.parse_fam(mild); used = set()
    a = line(themes, f, fam, rng.randint(*target), rng, used, hook=True); b = line(themes, f, fam, rng.randint(*target), rng, used, hook=True)
    return [a, b, a, b]
def adlibs(rng, n, themes=()): return [rng.choice(lex.ADLIB) for _ in range(n)]
if __name__ == '__main__':
    r = random.Random(5)
    for th in (['dark', 'night'], ['rain', 'city'], ['money', 'fire'], ['love', 'ghost']):
        print(th)
        for l in gen_verse(th, 4, (10, 12), 'AABB', r): print('  ', l['n'], l['text'])
        for l in gen_hook(th, r): print('   H', l['n'], l['text'])
