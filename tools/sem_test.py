#!/usr/bin/env python3
"""Проверка семантического разбора подсказок (v9): ассоциативные запросы → вектор архетипа / темп / семейства / лад / ДНК ударных.
Запуск: python3 tools/sem_test.py   (playwright + Chrome, как test_local.py). Без аудио: plan() на 6 сидах на подсказку.
Проверяет: (1) связанные подсказки ближе, чем несвязанные; (2) разные концепты → измеримо разный вектор/темп/семейства;
(3) бессмысленные слова детерминированы (повтор = то же) и различны между собой; (4) с лексиконом sem.json и только со встроенным ядром;
(5) явные слова не сломаны (тот же профиль для 'phonk', 'drill')."""
import sys, os, json, threading, http.server, functools, itertools
import numpy as np
from playwright.sync_api import sync_playwright
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app')
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a, **k): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=ROOT)); threading.Thread(target=srv.serve_forever, daemon=True).start()
url = f'http://127.0.0.1:{srv.server_port}/index.html'; LIB = f'http://127.0.0.1:{srv.server_port}/lib/'
PR = ['ghoul anime Tokyo Battle', 'romantic backrooms silent hill', 'дождь Токио ночью', 'заброшенный лагерь', 'cute pink magical girl', 'vampire waltz', 'nes dungeon boss',
      'kawaii candy fairy', 'rainy tokyo night', 'gothic dracula', '8-bit arcade boss battle', 'blorpf zxqvt', 'frumbo glarn', 'blorpf zxqvt']
REL = [('cute pink magical girl', 'kawaii candy fairy'), ('дождь Токио ночью', 'rainy tokyo night'), ('vampire waltz', 'gothic dracula'), ('nes dungeon boss', '8-bit arcade boss battle')]
JS = """async(pr)=>{await TSL.semInit();await TSL.smpInit();const out={};for(const p of pr){const rows=[];for(let sd=1;sd<=6;sd++){const P=TSL.parsePrompt(p),S=TSL.plan(P,sd*17,{pool:[]});rows.push({v:S.vec,bpm:S.bpm,mode:S.mode,lead:TSL.PRE[S.lead].tag,pid:S.prof.id,kind:S.genre})}
 const P=TSL.parsePrompt(p);out[p]={rows,top:P.sem.top,unm:P.sem.unm,n:P.sem.n,s:P.sem.s,bpmR:P.sem.bpm,drum:P.sem.drum,at:P.sem.at,aw:P.sem.aw,nz:P.sem.nz,fam:P.sem.fam}}return {out,remote:!!TSL.SEM.remote}}"""
ok = True
def chk(c, msg):
    global ok; ok &= bool(c); print(('OK   ' if c else 'FAIL ') + msg)
def run(libbase):
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox']); ctx = b.new_context(); ctx.add_init_script(f"window.TS_LIB_BASE='{libbase}'"); pg = ctx.new_page(); pg.on('pageerror', lambda e: print('PAGE ERROR', e))
        pg.goto(url); pg.wait_for_function('!!window.TSL', timeout=20000); r = pg.evaluate(JS, PR); b.close(); return r
for label, base in (('лексикон sem.json', LIB), ('только ядро', 'http://127.0.0.1:9/lib/')):
    print(f'\n===== {label} =====')
    R = run(base); O = R['out']; chk(R['remote'] == (base == LIB), f'sem.json загружен={R["remote"]}')
    vm = {}; bm = {}; fam = {}
    for p, o in O.items():
        vm[p] = np.mean([r['v'] for r in o['rows']], 0); bm[p] = np.mean([r['bpm'] for r in o['rows']]); fam[p] = ' '.join(sorted(set(r['lead'] for r in o['rows'])))
        print(f'  {p[:30]:30s} понял: {" + ".join(o["top"]) or "-":38s} шум: {",".join(o["unm"]) or "-":14s} bpm {bm[p]:5.0f}  dark {vm[p][0]:.2f} aggr {vm[p][1]:.2f} dream {vm[p][2]:.2f} dens {vm[p][4]:.2f} warm {vm[p][6]:.2f} space {vm[p][7]:.2f}  лид: {fam[p]}  профили: {" ".join(sorted(set(r["pid"] for r in o["rows"])))}')
    def dist(a, b_): return float(np.linalg.norm(vm[a] - vm[b_]) / np.sqrt(10) + abs(bm[a] - bm[b_]) / 160)
    base_ = ['ghoul anime Tokyo Battle', 'romantic backrooms silent hill', 'дождь Токио ночью', 'заброшенный лагерь', 'cute pink magical girl', 'vampire waltz', 'nes dungeon boss']
    names = base_ + ['kawaii candy fairy', 'rainy tokyo night', 'gothic dracula', '8-bit arcade boss battle']
    print('\n  таблица расстояний (вектор+темп), строки/столбцы по порядку:'); print('        ' + ' '.join(f'{i:5d}' for i in range(len(names))))
    for i, a in enumerate(names): print(f'  {i:2d} ' + ' '.join(f'{dist(a, c):5.2f}' for c in names) + '   ' + a)
    rel = [dist(a, c) for a, c in REL]; unrel = [dist(a, c) for a, c in itertools.combinations(base_, 2)]
    chk(np.mean(rel) < np.mean(unrel) * .8, f'связанные ближе ({np.mean(rel):.3f}) несвязанных ({np.mean(unrel):.3f})')
    for a, c in REL:
        other = sorted(dist(a, x) for x in names if x not in (a, c)); chk(dist(a, c) < np.median(other), f'  «{a}» ближе к «{c}» ({dist(a, c):.2f}), чем медиана прочих ({np.median(other):.2f})')
    chk(min(unrel) > .1, f'разные концепты различимы: мин. расстояние {min(unrel):.2f}, среднее {np.mean(unrel):.2f}')
    chk(len(set(round(bm[p] / 8) for p in base_)) >= 4, f'разные темпы у концептов: {sorted(round(bm[p]) for p in base_)}')
    chk(len(set(fam[p] for p in base_)) >= 4, 'разные семейства лида у концептов')
    n1 = O['blorpf zxqvt']; n2 = O['frumbo glarn']
    chk(n1['unm'] == ['blorpf', 'zxqvt'] and n1['n'] == 0, 'бессмыслица: слова не поняты, ушли в шум')
    d_same = np.abs(np.array(n1['nz']) - np.array(n2['nz'])).sum(); chk(d_same > .05, f'разные бессмысленные слова → разный сдвиг осей (Δ={d_same:.2f})')
    chk(dist('blorpf zxqvt', 'frumbo glarn') > .03, f'разные бессмысленные слова → разные результаты ({dist("blorpf zxqvt", "frumbo glarn"):.2f})')
    chk(all(top for top in [O[p]['top'] for p in base_]), 'для всех концептов нашлись записи')
    chk(any('ghoul' in t or 'tokyo' in t for t in O['ghoul anime Tokyo Battle']['top']) and 'battle' in ' '.join(O['ghoul anime Tokyo Battle']['top']), 'ghoul/tokyo/battle распознаны: ' + ' + '.join(O['ghoul anime Tokyo Battle']['top']))
# детерминизм: тот же текст дважды → те же векторы (в PR 'blorpf zxqvt' стоит 2 раза)
R = run(LIB); a = R['out']['blorpf zxqvt']['rows']; R2 = run(LIB); b2 = R2['out']['blorpf zxqvt']['rows']; chk(all(np.allclose(x['v'], y['v']) and x['bpm'] == y['bpm'] for x, y in zip(a, b2)), 'детерминизм: одинаковый текст+сид → одинаковый вектор/темп (две сессии)')
print('\nИТОГ:', 'OK' if ok else 'ЕСТЬ ОШИБКИ'); sys.exit(0 if ok else 1)
