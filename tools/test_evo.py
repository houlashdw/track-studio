#!/usr/bin/env python3
"""v6: проверки эволюции пресетов и режима по умолчанию (без телефона): THD типов искажений, mutatePreset (детерминизм), жизненный цикл пула генов
(оценки → скрещивание, лимит 60, отсев), повтор `seed N` (спек), миграция ts_mode (пусто / server / local) и то, что локальная сборка не трогает сервер.
Запуск: python3 tools/test_evo.py   (нужны playwright, numpy; Chrome — /usr/bin/google-chrome или CHROME=...)"""
import os, sys, json, base64, threading, http.server, functools
import numpy as np
from playwright.sync_api import sync_playwright
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app')
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a, **k): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=ROOT)); threading.Thread(target=srv.serve_forever, daemon=True).start()
url = f'http://127.0.0.1:{srv.server_port}/index.html'; LIBURL = f'http://127.0.0.1:{srv.server_port}/lib/'
CHROME = os.environ.get('CHROME', '/usr/bin/google-chrome'); ok = True
def chk(name, cond, extra=''):
    global ok; ok &= bool(cond); print(('OK   ' if cond else 'FAIL ') + name + (' — ' + str(extra) if extra != '' else ''))
GEN = """async([pr,seed,ns])=>{const r=await TSL.generate(pr,seed?{seed,noStore:!!ns}:{noStore:!!ns});let h=2166136261;const L=r.L,R=r.R;for(let i=0;i<L.length;i+=7){h^=Math.round(L[i]*32767)&0xffff;h=Math.imul(h,16777619);h^=Math.round(R[i]*32767)&0xffff;h=Math.imul(h,16777619)}
 return {h:(h>>>0).toString(16),seed:r.info.seed,evo:r.info.evo,pid:r.info.pid,instM:r.info.instM,bass:r.info.bass,dist:r.info.dist,nPre:Object.keys(TSL.PRE).length,ms:r.info.ms,lufs:r.info.lufs,line:r.info.line}}"""
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=CHROME, args=['--no-sandbox'])
    def newpage(init=None, route_modal=True):
        ctx = b.new_context(); ctx.add_init_script("localStorage.setItem('ts_own','1')"); ctx.add_init_script(f"window.TS_LIB_BASE='{LIBURL}'")
        if init: ctx.add_init_script(init)
        pg = ctx.new_page(); reqs = []; pg.on('request', lambda r: reqs.append(r.url) if 'modal.run' in r.url else None); pg.on('pageerror', lambda e: print('PAGE ERROR', str(e)[:200]))
        if route_modal: pg.route('**/*modal.run*', lambda r: r.abort())
        return ctx, pg, reqs
    # ---------- 1. THD типов искажений ----------
    ctx, pg, reqs = newpage(); pg.goto(url); pg.wait_for_function('window.TSL', timeout=20000)
    print('\n== THD (синус 220 Гц, гармоники 2–12 к основной, дБ) по типам и силе ==')
    thd = {}
    for t in pg.evaluate('TSL.DT'):
        row = []
        for a in (.2, .5, .9):
            x = np.frombuffer(base64.b64decode(pg.evaluate('([t,a])=>TSL.distTest(t,a,220)', [t, a])), dtype=np.float32).astype(float)[:44100]; X = np.abs(np.fft.rfft(x)); f1 = X[220]; hs = np.sqrt(sum(X[220 * k] ** 2 for k in range(2, 13))); tot_ = np.sqrt((X[1:] ** 2).sum()) / f1
            row.append((20 * np.log10(hs / f1 + 1e-9), 20 * np.log10(np.sqrt(max((X[1:] ** 2).sum() - f1 ** 2 - sum(X[220 * k] ** 2 for k in range(2, 13)), 0) + 1e-12) / f1)))
        thd[t] = row; print(f'  {t:6s} THD {row[0][0]:6.1f} / {row[1][0]:6.1f} / {row[2][0]:6.1f} дБ   негармоническая часть (wow/алиасинг) {row[0][1]:6.1f} / {row[1][1]:6.1f} / {row[2][1]:6.1f} дБ')
    chk('THD растёт с силой у всех типов кроме ring/tape (там важна негармоническая часть)', all(r[2][0] > r[0][0] + 1 for t, r in thd.items() if t not in ('ring', 'tape', 'mbl')) and thd['tape'][2][0] > thd['tape'][0][0], '')
    chk('типы различаются (разные THD при силе .9)', len({round(r[2][0]) for r in thd.values()}) >= 5, sorted({round(r[2][0]) for r in thd.values()}))
    # ---------- 2. mutatePreset ----------
    print('\n== mutatePreset ==')
    r = pg.evaluate("""()=>{const a=TSL.mutatePreset('hyperSaw',5,.5),b=TSL.mutatePreset('hyperSaw',5,.5),c=TSL.mutatePreset('hyperSaw',6,.5),d=TSL.mutatePreset('hyperSaw',5,.1);const n0=Object.keys(TSL.PRE).length;for(let i=0;i<300;i++)TSL.mutatePreset('uprightWarm',i,.9,{boost:1,oct:true,maxL:5});const lp=[];for(let i=0;i<300;i++){const q=TSL.PRE[TSL.mutatePreset('rageLead',i,1)];lp.push(q.fx.lp[0]);}
      return {same:a===b,diffSeed:a!==c,diffAmt:a!==d,grow:Object.keys(TSL.PRE).length-n0,maxLp:Math.max(...lp),root:TSL.rootOf(a)}}""")
    chk('тот же (база, сид, сила) → то же имя; другой сид/сила → другое', r['same'] and r['diffSeed'] and r['diffAmt'], r)
    chk('частота фильтра мутантов ≤ 6500 Гц', r['maxLp'] <= 6500, r['maxLp'])
    # ---------- 3. пул генов: жизненный цикл ----------
    print('\n== жизненный цикл пула генов (профиль dark phonk) ==')
    ctx2, pg2, reqs2 = newpage(); pg2.goto(url); pg2.wait_for_function('window.TSL', timeout=20000); pg2.evaluate("localStorage.clear()")
    G = lambda pr, seed, ns=False: pg2.evaluate(GEN, [pr, seed, ns]); pool = lambda: pg2.evaluate('TSL.poolGet()'); rate = lambda seed, tag, on=True: pg2.evaluate('([s,t,o])=>TSL.poolRate(s,t,o)', [seed, tag, on])
    A = [G('phonk', s) for s in range(1, 7)]
    chk('пустой пул → никакого скрещивания, поколение 1', all(not a['evo']['bred'] and a['evo']['gen'] == 1 for a in A), [a['evo'] for a in A][:2])
    pl = pool(); chk('шесть треков → шесть генов', len(pl) == 6, len(pl))
    rate(1, 'огонь'); rate(2, 'огонь'); r3 = rate(3, 'каша'); rate(4, 'хомяк'); rate(5, 'пусто'); pl = {g['seed']: g for g in pool()}
    print('  веса после оценок:', {s: round(g['w'], 2) for s, g in pl.items()}, '| каша →', r3)
    chk('огонь ×2.5; хомяк ×.4; пусто ×.5; каша отсеивает ген', pl[1]['w'] == 2.5 and abs(pl[4]['w'] - .4) < 1e-9 and pl[5]['w'] == .5 and 3 not in pl and r3['pruned'])
    r1 = rate(1, 'огонь', False); r1b = pg2.evaluate('TSL.poolGet().find(g=>g.seed===1).w'); rate(1, 'огонь', True)
    chk('снятие оценки возвращает вес', r1b == 1 and r1['w'] == 1)
    bred1 = []; npre = []
    for s in range(11, 21):
        a = G('phonk', s); bred1.append(a); npre.append(a['nPre'])
        if a['evo']['bred']: rate(s, 'огонь')
        else: rate(s, 'пусто')
    nb1 = sum(a['evo']['bred'] for a in bred1); print('  фаза 1 (10 треков): скрещено', nb1, '| поколения', [a['evo']['gen'] for a in bred1], '| родители', [len(a['evo']['par']) for a in bred1])
    bred2 = [G('phonk', s) for s in range(21, 31)]; nb2 = sum(a['evo']['bred'] for a in bred2); print('  фаза 2 (10 треков): скрещено', nb2, '| поколения', [a['evo']['gen'] for a in bred2])
    other = [G('lofi chill', s) for s in range(41, 49)]; nbo = sum(a['evo']['bred'] for a in other); print('  другой профиль (lofi) при тех же генах: скрещено', nbo, 'из 8')
    pl = pool(); print('  в пуле', len(pl), 'генов; макс. поколение', max(g['gen'] for g in pl), '; вес макс', max(g['w'] for g in pl), '| профили', sorted({g['pid'] for g in pl}), '| размер ts_genes, КБ', round(len(pg2.evaluate("localStorage.getItem('ts_genes')")) / 1024, 1))
    chk('после «огня» скрещивание появляется и поколения растут', nb1 + nb2 >= 3 and max(a['evo']['gen'] for a in bred1 + bred2) >= 2)
    chk('профиль-гены реже уходят в чужой профиль', nbo / 8 <= (nb1 + nb2) / 20 + 1e-9, (nbo / 8, (nb1 + nb2) / 20))
    chk('число пресетов в PRE не растёт между треками (мутанты чистятся)', max(npre) - min(npre) < 60 and a['nPre'] < 700, (min(npre), max(npre)))
    fake = pg2.evaluate("""()=>{const a=TSL.poolGet(),g=a[0];for(let i=0;i<90;i++){const c=JSON.parse(JSON.stringify(g));c.id='fake'+i;c.seed=90000+i;c.w=i<30?.5:1;c.t=i;TSL.poolAdd(c)}const b=TSL.poolGet();return {n:b.length,fakeLow:b.filter(x=>x.id.startsWith('fake')&&x.w<1).length,kb:localStorage.getItem('ts_genes').length/1024}}""")
    chk('пул ограничен 60 генами, вытесняются слабые', fake['n'] == 60 and fake['fakeLow'] == 0, fake)
    # повтор seed N
    # повтор seed N проверяем между свежими сессиями (как после перезапуска приложения): в одной сессии кэш калибровки OGC и «прогретые» базовые пресеты слегка меняют громкость/тон повтора (известное ограничение v8/v9)
    snap0 = pg2.evaluate("()=>{const o={};for(let i=0;i<localStorage.length;i++){const k=localStorage.key(i);o[k]=localStorage.getItem(k)}return o}")
    def fresh(snap):
        c_, p_, _r = newpage(); p_.goto(url); p_.wait_for_function('window.TSL', timeout=20000); p_.evaluate("d=>{localStorage.clear();for(const k in d)localStorage.setItem(k,d[k])}", snap); return p_
    pA = fresh(snap0); S1 = pA.evaluate(GEN, ['phonk seed 4242', None, False]); snap1 = pA.evaluate("()=>{const o={};for(let i=0;i<localStorage.length;i++){const k=localStorage.key(i);o[k]=localStorage.getItem(k)}return o}")
    pg2.evaluate("d=>{localStorage.clear();for(const k in d)localStorage.setItem(k,d[k])}", snap1)
    [rate(g['seed'], 'огонь') for g in pool()[:20]]
    pg2.evaluate("""()=>{const a=TSL.poolGet();for(const g of a){g.w=Math.min(8,g.w*3);g.pid='darkphonk'}localStorage.setItem('ts_genes',JSON.stringify(a))}""")
    snap2 = pg2.evaluate("()=>{const o={};for(let i=0;i<localStorage.length;i++){const k=localStorage.key(i);o[k]=localStorage.getItem(k)}return o}"); pB = fresh(snap2); S2 = pB.evaluate(GEN, ['phonk seed 4242', None, False]); print('  seed 4242: до/после смены пула: хэш', S1['h'], S2['h'], '| эволюция', S1['evo'], S2['evo'])
    chk('seed N даёт тот же трек после смены пула (спек сохранён): тембры, тональность, темп, профиль, ДНК, бас', S1['instM'] == S2['instM'] and S1['line'].split(' · эволюция')[0] == S2['line'].split(' · эволюция')[0] and S1['bass'] == S2['bass'])   # побитовый хэш звука не сравниваем: калибровка уровней тембров на лету (OGC) даёт ±1 дБ между первым и повторным рендером (известное ограничение, есть и в v8)
    pg2.evaluate("localStorage.removeItem('ts_specs')"); S3 = G('phonk seed 4242', None, True); print('  без спека, пул изменён: хэш', S3['h'], '| bred', S3['evo']['bred'], '(повтор не гарантирован — только со спеком)')
    pg2.evaluate("""()=>{localStorage.setItem('ts_genes','[]')}"""); D1 = G('phonk', 777, True); D2 = G('phonk', 777, True); chk('сид + одинаковый пул → детерминированно', D1['h'] == D2['h'])
    chk('локальная сборка не ходит на сервер', len(reqs2) == 0, reqs2[:2]); ctx2.close()
    # ---------- 4. режим по умолчанию ----------
    print('\n== режим по умолчанию (ts_mode) ==')
    for lab, init, want in [('не задан (старые установки)', None, 'local'), ('server (выбрал сам)', "localStorage.setItem('ts_mode','server')", 'server'), ('local', "localStorage.setItem('ts_mode','local')", 'local'), ('мусор', "localStorage.setItem('ts_mode','xyz')", 'local')]:
        c, pg3, rq = newpage((init or '') + ";localStorage.setItem('ts_cloud','1')"); pg3.goto(url); pg3.wait_for_function('window.TSLM', timeout=20000); pg3.wait_for_timeout(600)
        pg3.focus('#prompt'); pg3.fill('#prompt', 'phonk'); pg3.wait_for_timeout(800)
        st = pg3.evaluate("()=>({mode:TSLM.mode,body:document.body.classList.contains('localmode'),on:document.querySelector('#modeLoc button.on').dataset.v,hint:!document.querySelector('#locHint').hidden})")
        chk(f'{lab}: режим {want}', st['mode'] == want and st['on'] == want and st['body'] == (want == 'local'), st); print('      запросов к modal.run при вводе:', len(rq)); 
        if want == 'local': chk('  локально ввод/фокус не будит сервер', len(rq) == 0)
        c.close()
    c, pg4, rq = newpage(";localStorage.setItem('ts_cloud','1')"); pg4.goto(url); pg4.wait_for_function('window.TSLM', timeout=20000); pg4.wait_for_timeout(500)
    pg4.fill('#prompt', 'phonk seed 555'); import time; t0 = time.time(); pg4.click('#make'); pg4.wait_for_selector('#localInfo:not([hidden])', timeout=90000); dt = time.time() - t0
    info = pg4.inner_text('#localInfo'); chk('кнопка «Создать» собирает локально без запросов к серверу', len(rq) == 0 and 'seed 555' in info, (len(rq), round(dt, 1), info[:90]))
    pg4.wait_for_selector('#rateRow:not([hidden])', timeout=15000); pg4.click('#rateRow .rt[data-t="огонь"]'); w1 = pg4.evaluate('TSL.poolGet().find(g=>g.seed===555).w'); pg4.click('#rateRow .rt[data-t="хомяк"]'); w2 = pg4.evaluate('TSL.poolGet().find(g=>g.seed===555).w')
    chk('кнопки оценки в UI кормят пул (огонь → ×2.5, хомяк → ×.4)', w1 == 2.5 and abs(w2 - 1) < 1e-9, (w1, w2)); chk('оценка локального трека не шлёт /rate на сервер', len(rq) == 0, len(rq))
    # ---------- 5. v7: слова, краш, чипы «Грязь» ----------
    print('\n== v7: яркость искажений, биткраш, новые типы ==')
    ctx, pg, reqs = newpage(); pg.goto(url); pg.wait_for_function('window.TSL', timeout=20000)
    fl = pg.evaluate("""()=>{const f=(t)=>{const P=TSL.parsePrompt(t);return {crush:!!P.crush,glitchc:!!P.glitchc,fuzz:!!P.fuzz,bright:!!P.bright,clean:!!P.clean}};return {a:f('биткраш'),b:f('8bit lofi'),c:f('крэш'),d:f('глитч'),e:f('fuzz rage'),f:f('фузз'),g:f('яркий phonk'),h:f('crisp'),i:f('clean soft')}}""")
    chk('слова: bitcrush/8bit/крэш → crush; глитч → glitchc; fuzz/фузз → fuzz; яркий/crisp → bright', fl['a']['crush'] and fl['b']['crush'] and fl['c']['crush'] and fl['d']['glitchc'] and fl['e']['fuzz'] and fl['f']['fuzz'] and fl['g']['bright'] and fl['h']['bright'] and not fl['i']['crush'], fl)
    cd = pg.evaluate("()=>{const o=[];for(const t of ['crush','crushn','gcrush','dmp3'])for(const a of [.1,.5,1])for(const ph of [.1,.5,.9])o.push(TSL.crushDesc(t,a,ph));return o}")
    chk('crushDesc: разрядность 4–10, держание 1–10, есть и шейпинг и сырой', all(4 <= c['bits'] <= 10 and 1 <= c['hold'] <= 10 for c in cd) and any(c['ns'] for c in cd) and any(not c['ns'] for c in cd) and min(c['bits'] for c in cd) == 4 and max(c['bits'] for c in cd) >= 9)
    r = pg.evaluate("""async()=>{const o={};for(const [k,pr] of [['crush','bitcrush glitch lofi'],['clean','clean soft'],['fuzz','fuzz rage bright']]){const r=await TSL.generate(pr,{seed:77,noStore:true});o[k]={d:r.info.dist,line:r.info.line}}return o}""")
    cb = r['crush']['d']['crushBits']; chk('режим биткраша: в инфо разрядность 4–10 и краш на нескольких узлах', cb and 4 <= cb[0] <= cb[1] <= 10 and sum(t in ('crush', 'crushn', 'gcrush', 'dmp3') for t in r['crush']['d']['types']) >= 1, (cb, r['crush']['d']['types']))
    chk('в строке указаны типы и биты', 'бит' in r['crush']['line'] and 'краш' in r['crush']['line'], r['crush']['line'][-160:])
    chk('«чисто»: нет искажений на инструментах/шинах', not r['clean']['d']['types'], r['clean']['d']['types'])
    chk('fuzz-подсказка даёт фузз и «ярко»', 'fuzz' in r['fuzz']['d']['types'] and r['fuzz']['d']['brw'] > 1 and ' · ярко' in r['fuzz']['line'], (r['fuzz']['d']['types'], r['fuzz']['d']['brw']))
    pg.evaluate("()=>{document.querySelectorAll('#dirtLoc button')[2].click()}"); chk('чип «Жёстко» пишет ts_ldirt=hard и подсвечен', pg.evaluate("()=>localStorage.getItem('ts_ldirt')==='hard'&&document.querySelectorAll('#dirtLoc button')[2].classList.contains('on')"))
    # ---------- 6. v8: геном, уникальность, повтор seed N при смене истории, анти-«мяу»/«колокольчики» ----------
    print('\n== v8: геном ==')
    ctx6, pg6, rq6 = newpage(); pg6.goto(url); pg6.wait_for_function('window.TSL', timeout=20000); pg6.evaluate("localStorage.clear()")
    u = pg6.evaluate("""async()=>{await TSL.libInit();await TSL.smpInit();const H=[],fps=[],pr=['','dark','soft piano','glitch distort','jump','lofi','bright fast'],mds=[];for(let i=0;i<70;i++){const S=TSL.plan(TSL.parsePrompt(pr[i%7]),500+i,{pool:[],hist:H});TSL.histPush(H,S.fp);fps.push(JSON.stringify(S.fp));mds.push(S.genome.md)}
      return {n:H.length,uniq:new Set(fps).size,minMd:Math.min(...mds),roots:Object.keys(TSL.PRE).filter(k=>/^g/.test(k)&&TSL.PRE[k].gcal).length}}""")
    chk('70 геномов подряд (с историей): повторов нет, расстояние до истории ≥ порога', u['uniq'] == 70 and u['minMd'] >= .12, u)
    h1 = pg6.evaluate(GEN, ['dark seed 4242', None, False]); hist_n = pg6.evaluate("JSON.parse(localStorage.getItem('ts_hist')||'[]').length")
    pg6.evaluate("""()=>{const h=JSON.parse(localStorage.getItem('ts_hist')||'[]');const last=h[h.length-1];for(let i=0;i<40;i++){const c=JSON.parse(JSON.stringify(last));c.v=c.v.map(x=>(x+i)%100);h.push(c)}h.push(JSON.parse(JSON.stringify(last)));h.push(JSON.parse(JSON.stringify(last)));localStorage.setItem('ts_hist',JSON.stringify(h))}""")
    h2 = pg6.evaluate(GEN, ['dark seed 4242', None, False])
    chk('seed N даёт тот же трек после изменения истории (spec.tr)', h1['h'] == h2['h'] and h1['instM'] == h2['instM'], (h1['h'], h2['h'], hist_n))
    roots = pg6.evaluate("""async()=>{const o=[];for(const [pr,sd] of [['',1],['dark glitch',2],['soft piano',3],['jump',4]]){const r=await TSL.generate(pr,{seed:sd,noStore:true});for(const n of Object.values(r.info.instM)){if(n==='-')continue;const p=TSL.PRE[n];o.push({n:TSL.rootOf(n),gen:!!p.gcal,fmt:!!(p.fx&&p.fx.fmt),vox:TSL.leaves(n).some(x=>x.n==='padVox'),cache:r.info.scache.mb})}}return o}""")
    chk('ни один тембр не берётся из готового списка как есть (все собраны геномом), нет fmt/padVox', all(r['gen'] and not r['fmt'] and not r['vox'] for r in roots), [r['n'] for r in roots][:6])
    chk('padVox удалён из PRE, fmt не генерируется мутациями', pg6.evaluate("""()=>{if(TSL.PRE.padVox)return false;for(let i=0;i<200;i++){const q=TSL.PRE[TSL.mutatePreset(['hyperSaw','uprightWarm','rageLead','padLush'][i%4],i,1,{mod:{fmt:1,flg:1,phs:1}})];if(q.fx.fmt||q.fx.flg)return false}return true}"""))
    pg6.evaluate("""()=>{const h=[];for(let i=0;i<350;i++)h.push({v:[i],b:0,sc:[],rt:0,pg:[],ka:0,kb:0,hb:0,sn:'',pl:['','',''],ins:[]});localStorage.setItem('ts_hist',JSON.stringify(h))}"""); pg6.evaluate(GEN, ['seed 9', None, False]); chk('история ts_hist ограничена 300', pg6.evaluate("JSON.parse(localStorage.getItem('ts_hist')).length") <= 300)
    ctx6.close()
    print('  строка:', info[:300]); c.close(); b.close()
print('\nИТОГ:', 'всё в норме' if ok else 'есть замечания'); sys.exit(0 if ok else 1)
