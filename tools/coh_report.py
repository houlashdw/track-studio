#!/usr/bin/env python3
"""Сводка по JSON от coh_stats.py (до/после): доля треков с игрушечным элементом по подсказкам + разнообразие семейств по ролям.
python3 tools/coh_report.py before1.json before2.json -- after1.json after2.json"""
import sys, json, collections
a = sys.argv[1:]; i = a.index('--') if '--' in a else len(a)
def load(fs):
    rows = {}
    for f in fs: rows.update(json.load(open(f))['rows'])
    return rows
def toy(r):
    nm = [k for k in r['kinds'] if not k.split(':')[1].startswith('a_') and not k.endswith(':air') or k.endswith(':air') and k.split(':')[0] in 'LCA']
    nm = [k for k in nm if not k.split(':')[1].startswith('a_') and k != 'P:horn' and not k.endswith(':cow')]
    au = []
    for key, d in r['desc'].items():
        role = key.split(':')[0]
        if role not in ('L', 'C', 'A', 'S', 'Lb'): continue
        if d['top3'] >= .8 and d['harm'] <= 5 and d['len'] >= .3 and d['att'] > .01: au.append(role + ':flute')
        if role != 'S' and d['d20'] < .5 and d['cen'] > 2300 and d['harm'] <= 9 and d['top3'] > .5: au.append(role + ':mallet')
        if d['oe'] > 3.2 and d['top3'] > .6 and d['cen'] > 1800 and d['harm'] >= 4: au.append(role + ':chip')
        if d['vib'] > 22 and d['top3'] > .6 and role != 'P': au.append(role + ':vib')
    return nm, au
def rep(rows):
    out = {}
    for pr, rs in rows.items():
        n = len(rs); cn = ca = cany = 0; kinds = collections.Counter(); fam = {r: collections.Counter() for r in 'LCAP'}; rep5 = {r: 0 for r in 'LAP'}
        for i, r in enumerate(rs):
            nm, au = toy(r); cn += bool(nm); ca += bool(au); cany += bool(nm or au)
            for k in set(nm + au): kinds[k.split(':')[1]] += 1
            for ro in 'LCAP':
                if r['fam'].get(ro): fam[ro][r['fam'][ro]] += 1
        for ro in 'LAP':
            c = 0
            for i in range(1, n): c += rs[i]['fam'].get(ro) in [rs[j]['fam'].get(ro) for j in range(max(0, i - 5), i)]
            rep5[ro] = round(100 * c / (n - 1))
        dist = {ro: len(fam[ro]) for ro in 'LCAP'}
        # разнообразие на окне 40 треков: число семейств
        d40 = {ro: round(sum(len(set(r['fam'].get(ro) for r in rs[j:j + 40])) for j in range(0, n - 39, 20)) / max(1, len(range(0, n - 39, 20))), 1) for ro in 'LCAP'}
        out[pr] = dict(n=n, toy_name=round(100 * cn / n, 1), toy_aud=round(100 * ca / n, 1), toy_any=round(100 * cany / n, 1), kinds={k: round(100 * v / n) for k, v in kinds.most_common()}, fam_total=dist, fam_per40=d40, rep5=rep5)
    return out
B = rep(load(a[:i])) if i else {}; A = rep(load(a[i + 1:])) if i < len(a) else {}
for pr in (B or A):
    for nm, R in (('ДО', B), ('ПОСЛЕ', A)):
        if pr in R: print('%-14s %-6s toy_any %5.1f%% (имена %5.1f, аудио %5.1f) kinds %s | семейств за 40: %s | повтор5 %s' % (pr, nm, R[pr]['toy_any'], R[pr]['toy_name'], R[pr]['toy_aud'], R[pr]['kinds'], R[pr]['fam_per40'], R[pr]['rep5']))
def tot(R, k): return round(sum(R[p][k] for p in R) / len(R), 1)
if B and A: print('СРЕДНЕЕ toy_any: ДО %s -> ПОСЛЕ %s; имена %s -> %s' % (tot(B, 'toy_any'), tot(A, 'toy_any'), tot(B, 'toy_name'), tot(A, 'toy_name')))
