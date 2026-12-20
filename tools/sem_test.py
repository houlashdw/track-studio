#!/usr/bin/env python3
"""Проверка семантического разбора подсказок (v9): ассоциативные запросы → вектор архетипа / темп / семейства / лад / ДНК ударных.
Запуск: python3 tools/sem_test.py   (playwright + Chrome, как test_local.py). Без аудио: plan() на 6 сидах на подсказку.
Проверяет: (1) связанные подсказки ближе, чем несвязанные; (2) разные концепты → измеримо разный вектор/темп/семейства;
(3) бессмысленные слова детерминированы (повтор = то же) и различны между собой; (4) с лексиконом sem.json и только со встроенным ядром;
(5) явные слова не сломаны (тот же профиль для 'phonk', 'drill').
v38 (часть B): 60 обычных подсказок (RU/EN, ситуации, сленг, опечатки, отрицания, «больше/меньше», темп числом/словами): доля понятых слов, число смысловых признаков,
отрицания работают в нужную сторону, детерминизм, повтор старых подсказок = база (--base старый_app), промпт для ИИ и UI-кнопка.
Флаги: --app DIR (по умолчанию ../app), --base DIR (прежняя версия для сравнения), --json F (метрики), --cmp F (сравнить с прежним json), --quick (без generate/UI)."""
import sys, os, json, re, threading, http.server, functools, itertools
import numpy as np
from playwright.sync_api import sync_playwright
def _arg(k, d=None):
    return sys.argv[sys.argv.index(k) + 1] if k in sys.argv else d
ROOT = os.path.abspath(_arg('--app', os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))); BASE = _arg('--base'); QUICK = '--quick' in sys.argv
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
def chk(c, msg, *more):
    global ok; ok &= bool(c); print(('OK   ' if c else 'FAIL ') + msg + ((' ' + str(more[0])[:140]) if more else ''))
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

# ===================== (B) v38: обычный человеческий язык =====================
PROMPTS60 = [
 'мрачный дождливый трэп про Токио', 'для качалки', 'грустный бит под ночную поездку', 'как будто аниме-опенинг', 'агрессивно но не каша',
 'чилл для учёбы', 'злой дрилл 140', 'что-то необычное', 'милая мелодия + тяжёлый бас', 'музыка для утренней пробежки',
 'бит для катки в доту, напряжённый', 'нежная колыбельная на пианино', 'жирный бас и быстрые хэты', 'медленный и тягучий, как будто под водой', 'весёлый летний бит для пляжа',
 'тревожный саундтрек для хоррор-игры', 'атмосфера заброшенной больницы', 'романтичный джаз для свидания', 'бит без баса, только мелодия и ударные', 'не слишком быстро, но с драйвом',
 'в два раза быстрее, чем обычно', 'сто сорок ударов в минуту, злой', 'очень очень тёмный фонк', 'чуть-чуть грустный лоуфай', 'больше баса, меньше хэтов',
 'без дисторшна, чисто и мягко', 'ночной город неон киберпанк', 'эпичный боевой саундтрек как в кино', 'бангер для клуба, качает жёстко', 'космос, невесомость, медленно',
 'dark rainy trap about Tokyo', 'gym workout beast mode', 'sad beat for a late night drive', 'like an anime opening', 'aggressive but not messy',
 'chill study beats', 'angry drill 140 bpm', 'something weird and experimental', 'cute melody with heavy bass', 'no drums just pads',
 'not too fast, kinda dreamy', 'twice as fast', 'one hundred and forty bpm hard trap', 'super dark phonk, no hats', 'more bass, less melody',
 'lo-fi hip hop for a cozy rainy day with coffee', 'epic cinematic trailer music', '80s synthwave retro night drive', 'happy upbeat summer vibes', 'creepy haunted house',
 'мрачный трэпп про Токио дожд', 'chill лоуфай для учебы piano', 'тёмный dark фонк slow', 'aggresive drill bpm 150 bass boosted', 'sad lofy beat',
 'грусть', 'fire', 'вайбовый ночной бит без мелодии, только 808 и хэты',
 'Хочу чтобы трек звучал как будто ты едешь ночью по пустому шоссе после тяжёлого дня, за окном дождь, в голове грусть, но не депрессивно, а скорее задумчиво, с мягким пианино и глубоким басом, без резких ударных, не слишком быстро, медленный темп, потом ближе к концу чуть бодрее',
 'I want an aggressive hard-hitting beat for a boss fight in a cyberpunk city with distorted bass, fast hi-hats, a dark atmosphere and a catchy synth lead, but please do not make it too messy and no vocals',
]
OLDSTOP = set('a,about,an,and,at,be,beat,create,do,feel,feeling,for,generate,give,i,in,is,it,just,kinda,like,make,me,music,my,need,of,on,or,please,pls,plz,so,some,something,song,sort,sound,sounds,style,that,the,this,to,track,vibe,want,with,бит,будто,бы,в,вайб,во,вроде,для,же,и,из,или,к,как,ко,ли,мне,мой,моя,музыка,мы,на,над,надо,не,немного,нужен,нужна,о,об,от,песня,по,под,пожалуйста,про,просто,с,свой,сделай,сделать,со,создай,создать,стиль,такая,такое,такой,типа,то,трек,хочу,что,это'.split(','))   # служебные слова прежней версии: фиксированная мерка «содержательных слов» для сравнения до/после
OLD_PR = ['', 'dark', 'soft', 'glitch', 'distort', 'bitcrush', 'soft piano lofi slow', 'phonk', 'ghoul anime Tokyo Battle', 'heavy 808 trap', 'дождь Токио ночью', 'заброшенный лагерь', 'cute pink magical girl', 'vampire waltz', 'nes dungeon boss', 'piano', 'lofi', 'ambient', 'drill', 'jump']
def serve(root):
    class H(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a, **k): pass
    sv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(H, directory=root)); threading.Thread(target=sv.serve_forever, daemon=True).start()
    return f'http://127.0.0.1:{sv.server_port}/index.html', f'http://127.0.0.1:{sv.server_port}/lib/'
JSB = """async([pr,old,seeds])=>{await TSL.semInit();await TSL.smpInit();const O=new Set(old);const out=[];
for(const p of pr){const P=TSL.parsePrompt(p),s=P.sem,nl=P.nl||null;
 const toks=p.toLowerCase().replace(/ё/g,'е').split(/[^a-zа-я0-9]+/).filter(w=>w.length>=3&&!/^\\d+$/.test(w)&&!O.has(w));
 const f=[];const g=(k,c)=>{if(c)f.push(k)};
 g('genre',P.genre||P.jump||P.brkg||P.pid||s.pid);
 g('tempo',P.bpm||P.fast||P.slow||s.bpm||(nl&&(nl.bpm||nl.bpmMul||nl.bpmR||(nl.ax&&nl.ax.tempo))));
 g('mode',P.major||P.minor||P.pent||P.lydian||P.arab||P.jazz||s.modes.length);
 g('mood',(s.n>0&&(s.mood.length||s.aw.some(x=>x>.15)))||P.dark||P.soft);
 g('inst',P.instInfo.keys.length||Object.keys(s.fam).length||P.bell||P.piano||P.pluck||P.flute||P.guitar||P.glass||P.saw||P.brass||P.marimba||P.strings);
 g('fx',P.dirty||P.crush||P.fuzz||P.lofiw||P.glitchc||P.bright||P.noisy||P.clean||Object.keys(s.fx).length);
 g('drums',s.drum||P.nodrums||P.b808||P.hardkit||P.dnb);
 g('change',nl&&nl.found&&nl.found.length);
 const sd=seeds.map(sd=>{const S=TSL.plan(TSL.parsePrompt(p),sd,{pool:[]});return {bpm:S.bpm,v:S.vec,lead:S.lead,mode:S.mode}});
 out.push({p,f,n:f.length,unm:s.unm,ntok:toks.length,top:s.top,nl:nl?{no:nl.no,more:nl.more,less:nl.less,dens:nl.dens,bpm:nl.bpm,mul:nl.bpmMul,R:nl.bpmR,ax:nl.ax,n:nl.n}:null,P:{b808:P.b808,fast:P.fast,slow:P.slow,bpm:P.bpm,clean:P.clean,dirty:P.dirty,nodrums:P.nodrums,vox:P.vox},sd})}
return out}"""
def runB(root_url, lib, prompts, seeds=(11, 22, 33)):
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox']); ctx = b.new_context(); ctx.add_init_script(f"window.TS_LIB_BASE='{lib}'"); pg = ctx.new_page(); pg.on('pageerror', lambda e: print('PAGE ERROR', e))
        pg.goto(root_url); pg.wait_for_function('!!window.TSL', timeout=30000); r = pg.evaluate(JSB, [prompts, sorted(OLDSTOP), list(seeds)]); b.close(); return r
def agg(R):
    tok = sum(r['ntok'] for r in R); unm = sum(len(r['unm']) for r in R)
    return dict(mean_feat=sum(r['n'] for r in R) / len(R), ge2=sum(1 for r in R if r['n'] >= 2) / len(R), noise=unm / max(1, tok), words_rec=(tok - unm) / len(R), lost_prompts=sum(1 for r in R if r['unm']), change=sum(1 for r in R if 'change' in r['f']))
print('\n===== (B) v38: 60 обычных подсказок =====')
url0, lib0 = serve(ROOT)
RB = runB(url0, lib0, PROMPTS60); A = agg(RB)
for r in RB[:0]: pass
print(f"  признаков на подсказку {A['mean_feat']:.2f}, подсказок с ≥2 признаками {A['ge2']*100:.0f}%, понятых слов на подсказку {A['words_rec']:.2f}, доля «шума» {A['noise']*100:.1f}% ({sum(len(r['unm']) for r in RB)} из {sum(r['ntok'] for r in RB)}), подсказок с потерянными словами {A['lost_prompts']}, с учтёнными «убрать/больше/меньше/темп» {A['change']}")
if '--cmp' in sys.argv:
    try:
        old = json.load(open(_arg('--cmp'))); print(f"  ДО: признаков {old['mean_feat']:.2f}, ≥2 признаков {old['ge2']*100:.0f}%, понятых слов {old['words_rec']:.2f}, шум {old['noise']*100:.1f}%, потерянных подсказок {old['lost_prompts']}, учтено «изменений» {old['change']}")
    except Exception as e: print('  --cmp не прочитан:', e)
if '--json' in sys.argv: json.dump(A, open(_arg('--json'), 'w'))
if '-v' in sys.argv:
    for r in RB: print(f"   {r['n']} {r['p'][:48]:48s} понял: {' + '.join(r['top']) or '-':34s} шум: {','.join(r['unm']) or '-'} nl: {json.dumps(r['nl'], ensure_ascii=False) if r['nl'] else '-'}")
chk(A['ge2'] >= .95, f"≥95 % подсказок дают ≥2 смысловых признака ({A['ge2']*100:.0f}%)")
chk(A['noise'] <= .08, f"доля «шума» среди содержательных слов ≤ 8 % ({A['noise']*100:.1f}%)")
chk(A['lost_prompts'] <= 8, f"подсказок с потерянными словами ≤ 8 из 60 ({A['lost_prompts']})")
byp = {r['p']: r for r in RB}
def has(p): return byp[p]
def mean_bpm(r): return float(np.mean([x['bpm'] for x in r['sd']]))
def mean_v(r, i): return float(np.mean([x['v'][i] for x in r['sd']]))   # DIMS: dark aggr dream glitch dens swing warm space grit tempo
r = has('бит без баса, только мелодия и ударные'); chk(r['nl'] and r['nl']['no'].get('bass') and not r['P']['b808'], 'отрицание: «без баса» → бас убран, 808-режим не включён')
r = has('super dark phonk, no hats'); chk(r['nl'] and r['nl']['no'].get('hats'), 'отрицание: «no hats» → хэты убраны')
r = has('no drums just pads'); chk(r['nl'] and r['nl']['no'].get('drums'), 'отрицание: «no drums» → ударные убраны')
r = has('без дисторшна, чисто и мягко'); chk(r['nl'] and r['nl']['no'].get('dist') and r['P']['clean'] and not r['P']['dirty'], 'отрицание: «без дисторшна» → чисто (не «дисторшн»)')
r = has('вайбовый ночной бит без мелодии, только 808 и хэты'); chk(r['nl'] and r['nl']['no'].get('melody'), 'отрицание: «без мелодии» → мелодия убрана')
r = has('не слишком быстро, но с драйвом'); chk(r['nl'] and r['nl']['mul'] and r['nl']['mul'] < 1, f"«не слишком быстро» → темп ниже, а не «быстро» (×{r['nl']['mul'] if r['nl'] else None})")
r = has('not too fast, kinda dreamy'); chk(r['nl'] and r['nl']['mul'] and r['nl']['mul'] < 1 and not r['P']['fast'], '«not too fast» → темп ниже')
for pn, pb in (('агрессивно но не каша', 'агрессивно'), ('aggressive but not messy', 'aggressive')):
    r = has(pn); rb = runB(url0, lib0, [pb])[0]; chk(r['nl'] and r['nl']['dens'] < 0 and mean_v(r, 4) < mean_v(rb, 4) - .03, f"«{pn}»: плотность (вектор dens) ниже, чем без «не каша»: {mean_v(r, 4):.2f} против {mean_v(rb, 4):.2f}")
r = has('больше баса, меньше хэтов'); chk(r['nl'] and r['nl']['more'].get('bass') and r['nl']['less'].get('hats'), '«больше баса, меньше хэтов» → разобрано в нужные стороны')
r = has('more bass, less melody'); chk(r['nl'] and r['nl']['more'].get('bass') and r['nl']['less'].get('melody'), '«more bass, less melody» → разобрано')
r = has('милая мелодия + тяжёлый бас'); chk(r['nl'] and r['nl']['more'].get('bass'), '«тяжёлый бас» → бас усилен')
rr = runB(url0, lib0, ['быстрый трэп', 'в два раза быстрее быстрый трэп', 'медленный трэп', 'в 2 раза медленнее медленный трэп'])
chk(mean_bpm(rr[1]) > mean_bpm(rr[0]) * 1.05 or round(mean_bpm(rr[1])) >= 178, f"«в два раза быстрее»: темп {mean_bpm(rr[0]):.0f} → {mean_bpm(rr[1]):.0f}")
chk(mean_bpm(rr[3]) < mean_bpm(rr[2]) * .8 or round(mean_bpm(rr[3])) <= 62, f"«в 2 раза медленнее»: темп {mean_bpm(rr[2]):.0f} → {mean_bpm(rr[3]):.0f}")
for pn, want in (('сто сорок ударов в минуту, злой', 140), ('злой дрилл 140', 140), ('one hundred and forty bpm hard trap', 140), ('angry drill 140 bpm', 140)):
    r = has(pn); chk(r['nl'] is not None and abs(r['sd'][0]['bpm'] - want) <= 1 and all(abs(x['bpm'] - want) <= 1 for x in r['sd']), f"темп из слов/числа: «{pn[:34]}» → {[round(x['bpm']) for x in r['sd']]}")
rb2 = runB(url0, lib0, ['тёмный трэп, медленный темп', 'mid-tempo trap']); chk(all(70 <= mean_bpm(x) <= 118 for x in rb2), f"классы темпа: медленный/mid → {[round(mean_bpm(x)) for x in rb2]}")
chk(any('качал' in t for t in has('для качалки')['top']) and mean_bpm(has('для качалки')) > 120, f"«для качалки» понято как зал/энергия (темп {mean_bpm(has('для качалки')):.0f})")
chk(any('поезд' in t for t in has('грустный бит под ночную поездку')['top']) and has('грустный бит под ночную поездку')['unm'] == [], 'ситуация: «ночная поездка» распознана')
chk(mean_v(has('чилл для учёбы'), 4) < .55 and mean_bpm(has('чилл для учёбы')) < 105, f"«чилл для учёбы» → спокойно ({mean_bpm(has('чилл для учёбы')):.0f} bpm)")
chk(mean_v(has('сто сорок ударов в минуту, злой'), 1) > .5, 'слово «злой» даёт агрессию')
# детерминизм: тот же текст дважды в разных сессиях → то же
RB2 = runB(url0, lib0, PROMPTS60[:20]); chk(all(a['sd'] == b['sd'] for a, b in zip(RB[:20], RB2)), 'детерминизм: тот же текст + сид → тот же вектор/темп/лид (две сессии, 20 подсказок × 3 сида)')
# старые подсказки: без новых слов — как раньше
if BASE:
    ub, lb = serve(os.path.abspath(BASE)); R_old = runB(ub, lb, OLD_PR); R_new = runB(url0, lib0, OLD_PR); dif = [a['p'] for a, b in zip(R_old, R_new) if a['sd'] != b['sd']]
    chk(not dif, f'старые подсказки ({len(OLD_PR)} шт.) дают тот же план, что база {os.path.basename(os.path.dirname(os.path.abspath(BASE)))}: расхождения {dif}')
# лексикон: записей и ключей
lx = json.load(open(os.path.join(ROOT, 'lib', 'sem.json'), encoding='utf8')); chk(len(lx['entries']) >= 1150, f"лексикон sem.json: {len(lx['entries'])} записей (было 941)")
if not QUICK:
    JSG = """async([pr,seed])=>{const r=await TSL.generate(pr,{seed,noStore:true});return {und:r.info.und,hints:r.info.hints,ai:r.info.ai,bpm:r.info.bpm,nl:r.info.nl,line:r.info.line}}"""
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox']); ctx = b.new_context(); ctx.add_init_script(f"window.TS_LIB_BASE='{lib0}'"); pg = ctx.new_page(); pg.on('pageerror', lambda e: print('PAGE ERROR', e)); pg.goto(url0); pg.wait_for_function('!!window.TSL', timeout=30000)
        BAN = re.compile(r'\b(drake|travis|kanye|eminem|metro boo|skrillex|taylor|beyonc|weeknd|post malone|lil |young |juice|xxx|swift)\b', re.I)
        for pr, sd in (('грустный бит под ночную поездку, без баса, не слишком быстро', 5), ('злой дрилл 140, больше баса, меньше хэтов, но не каша', 6), ('chill study beats with piano, no hats', 7), ('2 раза быстрее, для качалки', 8)):
            g = pg.evaluate(JSG, [pr, sd]); ai = g['ai']
            chk(ai and 0 < len(ai['style']) <= 300 and 'BPM' in ai['style'] and '[Verse 1]' in ai['lyrics'] and '[Chorus]' in ai['lyrics'], f"промпт для ИИ: «{pr[:34]}» → {len(ai['style']) if ai else 0} симв., теги секций есть")
            chk(not BAN.search(ai['text']) and re.fullmatch(r'[\x20-\x7e\n]+', ai['text']) is not None, '  англоязычный, без имён артистов')
            chk(len(g['und']) >= 4, '  строка «понял»: ' + ' | '.join(g['und'])[:200])
            print('     STYLE:', ai['style'])
            if 'без баса' in pr: chk('no bass' in ai['style'], '  «без баса» → «no bass line» в промпте')
            if 'no hats' in pr: chk('no hi-hats' in ai['style'], '  «no hats» → «no hi-hats» в промпте')
            if 'больше баса' in pr: chk('heavy' in ai['style'] and g['nl']['more'].get('bass'), '  «больше баса» → heavy bass в промпте')
            if '2 раза быстрее' in pr: chk(g['bpm'] > 150, f"  «2 раза быстрее»: темп {g['bpm']}")
        b.close()
    with sync_playwright() as p:   # UI-поток: кнопка «Промпт для ИИ» копирует текст, без запросов к серверу
        b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox']); ctx = b.new_context(permissions=['clipboard-read', 'clipboard-write']); ctx.add_init_script("localStorage.setItem('ts_own','1')"); ctx.add_init_script(f"window.TS_LIB_BASE='{lib0}';localStorage.setItem('ts_cloud','1')"); pg = ctx.new_page(); rq = []; pg.on('request', lambda r: rq.append(r.url) if 'modal.run' in r.url else None); pg.on('pageerror', lambda e: print('PAGE ERROR', str(e)[:200]))
        pg.route('**/*modal.run*', lambda r: r.abort()); pg.goto(url0); pg.wait_for_function('window.TSLM', timeout=30000); pg.wait_for_timeout(500)
        pg.fill('#prompt', 'мрачный трэп про Токио, без баса seed 77'); pg.click('#make'); pg.wait_for_selector('#aiRow:not([hidden])', timeout=120000)
        und = pg.inner_text('#localUnd'); chk('Жанр' in und and 'Темп' in und and 'убрал' in und and 'бас' in und, 'UI: блок «понял» показан, с жанром, темпом и «убрал: бас»', und.replace('\n', ' | '))
        pg.click('#aiPromptBtn'); pg.wait_for_selector('#aiBox:not([hidden])', timeout=5000); txt = pg.input_value('#aiText'); cb = pg.evaluate('navigator.clipboard.readText()')
        chk('STYLE' in txt and '[Chorus]' in txt and cb == txt, 'UI: «Промпт для ИИ» показал текст и скопировал в буфер', (len(txt), cb == txt))
        pg.evaluate("()=>{Object.defineProperty(navigator,'clipboard',{value:undefined,configurable:true})}"); pg.click('#aiCopyStyle'); pg.wait_for_timeout(300); chk(bool(pg.inner_text('#aiMsg').strip()), 'UI: без navigator.clipboard — запасной путь отвечает', pg.inner_text('#aiMsg'))
        chk(len(rq) == 0, 'UI: ни одного запроса к modal.run', len(rq)); b.close()

print('\nИТОГ:', 'OK' if ok else 'ЕСТЬ ОШИБКИ'); sys.exit(0 if ok else 1)
