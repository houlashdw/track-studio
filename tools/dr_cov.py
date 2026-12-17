#!/usr/bin/env python3
"""v39 (ts-version 41): покрытие ударных dr/ (LMMS+Stargate, CC0) и синт-мультисэмплов dr2/ (FreePats, CC0) планировщиком локального режима, без аудио.
N треков = подсказки × сиды: plan → compose → assign. Считает:
  • долю треков с паками dr_lm/dr_sg, файлов на трек (всего / из dr), долю dr по ролям — по палитре и по СЛОТАМ (событиям ударных) и ≤30 %-цель;
  • достижимость файлов dr (после дедупа по признакам; цель 100 %), разброс частот;
  • зоны dr2 (по стек-пресетам, всех слоёв) и долю треков с каждым синт-инструментом, роли;
  • петли dr2: размах огибающей и стык петли до/после выравнивания (flatLoop) по всем зонам — измеряется в браузере на декодированных OGG.
  --identical: без dr/dr2 (индексы dr недоступны или TS_LIB_OFF) результат побитово как у `git HEAD` (старый app) — по хэшу аудио 4 треков.
python3 tools/dr_cov.py [N=200] [--identical] [--loops]   (playwright, Chrome — /usr/bin/google-chrome или $CHROME; всё временное — в /dev/shm)"""
import sys, os, json, collections, threading, http.server, functools, time, subprocess, shutil, hashlib
from playwright.sync_api import sync_playwright
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..', 'app')
args = [a for a in sys.argv[1:] if not a.startswith('--')]; N = int(args[0]) if args else 200
IDENT = '--identical' in sys.argv; LOOPS = '--loops' in sys.argv or not IDENT; COV = not IDENT or '--cov' in sys.argv
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a, **k): pass
def serve(d):
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=d)); threading.Thread(target=srv.serve_forever, daemon=True).start(); return srv
PR = ['', 'trap', 'drill', 'phonk', 'plugg', 'rage', 'lofi', 'dark phonk 808', 'glitch hyperpop', 'dnb', 'cinematic piano', 'ambient soft', 'experimental', 'hard trap']
JS_COV = """async([prs,n])=>{await TSL.smpInit();const dr2=['sb1','sb2','sbr1','sbr2','sst1','sst2','nage','swp'];const lib=TSL.LIB;
const zones=(ty,m,acc,seen)=>{const p=TSL.PRE[ty];if(!p)return;if(p.eng==='lib'&&lib.idx&&lib.idx.inst[p.lib]){const pz=TSL.pickZone(lib.idx.inst[p.lib].zones,m);if(pz){acc.add(pz.z.f);seen.add(p.lib)}}if(p.mix)zones(p.mix.n,m,acc,seen);if(p.L)for(const l of p.L)zones(l.n,m+(l.oc||0),acc,seen)};
const o=[];const t0=performance.now();for(let i=0;i<n;i++){const pr=prs[i%prs.length],seed=i*7+3,S=TSL.plan(TSL.parsePrompt(pr),seed),E=TSL.compose(S);const used=TSL.assign(E,S);
 const slots={},slotsDr={};for(const e of E.drums){if(!e.f)continue;const it=TSL.KITC.by[e.f];if(!it)continue;slots[it.c]=(slots[it.c]||0)+1;if(it.dr)slotsDr[it.c]=(slotsDr[it.c]||0)+1}
 const pal={},palDr={};for(const c of Object.keys(S.pal)){pal[c]=S.pal[c].length;palDr[c]=S.pal[c].filter(x=>x.dr).length}
 const z=new Set(),seen=new Set();const ev=E.inst.slice();for(const e of ev)zones(e.ty,e.m,z,seen);if(S.bassL)for(const e of E.bl)zones(S.bassL,e.m,z,seen);
 const roles={};const nm=(r,x)=>{if(x)roles[r]=x};nm('lead',S.lead);nm('leadH',S.leadH);nm('C',S.counter);nm('A',S.arp);nm('P',S.pad);nm('S',S.stab);nm('B',S.bassL);
 const usedDr2=[];for(const [r,x] of Object.entries(roles)){const s2=new Set();zones(x,60,new Set(),s2);for(const q of s2)if(dr2.includes(q))usedDr2.push([r,q])}
 o.push({pr,f:used,fz:[...z],g:S.genre,pk:S.packs,slots,slotsDr,pal,palDr,dr2:usedDr2,top:S.prof.top||S.prof.id,drI:S.dr})}
 const drItems=TSL.DRS.items?Object.values(TSL.DRS.items).flat().map(x=>x.f):[];return{o,ms:performance.now()-t0,drOn:TSL.DRS.on,drN:TSL.DRS.n,drDup:TSL.DRS.dup,drItems,dr2On:TSL.dr2On(),bad:[...lib.bad]}}"""
JS_LOOP = """async()=>{const out=[];const ix=TSL.LIB.idx;const ac=new OfflineAudioContext(1,1,44100);for(const k of ['sbr1','sbr2','sst1','sst2','nage','swp']){const en=ix.inst[k];if(!en)continue;for(const z of en.zones){const ab=await (await fetch(TS_LIB_BASE+z.f)).arrayBuffer();const a=await ac.decodeAudioData(ab);const c0=a.getChannelData(0);const r=TSL.flatLoop(c0,en.loop);out.push({k,root:z.root,r})}}return out}"""
if COV or LOOPS:
    srv = serve(ROOT)
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox']); ctx = b.new_context(); base = f'http://127.0.0.1:{srv.server_port}'
        ctx.add_init_script(f"window.TS_LIB_BASE='{base}/lib/'")
        pg = ctx.new_page(); pg.on('pageerror', lambda e: print('PAGE ERROR', str(e)[:200])); pg.goto(base + '/index.html'); pg.wait_for_function('window.TSL')
        # libInit/smpInit вызываются внутри generate(): прогрев одним коротким треком
        pg.evaluate("async()=>{await TSL.generate('trap',{seed:1,noStore:true})}")
        if COV:
            r = pg.evaluate(JS_COV, [PR, N])
        lp = pg.evaluate(JS_LOOP) if LOOPS else None
        b.close()
    if COV:
        o = r['o']; n = len(o); print(f'треков {n}; plan+compose+assign {r["ms"]/n:.0f} мс/трек; dr включён: {r["drOn"]}, файлов dr после дедупа {r["drN"]} (дублей по признакам убрано {r["drDup"]}); dr2 в индексе: {r["dr2On"]}; плохих инструментов lib: {r["bad"]}')
        tot = [len(t['f']) for t in o]; ndr = [t['drI']['n'] if t['drI'] else 0 for t in o]
        print(f'файлов на трек: среднее {sum(tot)/n:.1f} (мин {min(tot)}, макс {max(tot)}); из dr: среднее {sum(ndr)/n:.1f} ({100*sum(ndr)/max(1,sum(tot)):.1f}% файлов), треков без dr {sum(1 for x in ndr if x==0)}')
        pc = collections.Counter(q for t in o for q in set(t['pk'])); print('доля треков с паком: ' + ', '.join(f'{k} {100*pc[k]/n:.0f}%' for k in ('dr_lm', 'dr_sg')))
        roles = ['kick', 'snare', 'clap', 'hat', 'ohat', 'perc', 'crash']; print('доля dr по ролям (слоты = события ударных | палитра), среднее по трекам / максимум трека:')
        allpass = True
        for c in roles:
            sh = [t['slotsDr'].get(c, 0) / max(1, t['slots'].get(c, 0)) for t in o]; ph = [t['palDr'].get(c, 0) / max(1, t['pal'].get(c, 1)) for t in o]
            print(f'  {c:6s} слоты {100*sum(sh)/n:5.1f}% / макс {100*max(sh):.0f}%   палитра {100*sum(ph)/n:5.1f}% / макс {100*max(ph):.0f}%'); allpass &= max(ph) <= .34
        tsl = sum(sum(t['slotsDr'].values()) for t in o) / max(1, sum(sum(t['slots'].values()) for t in o)); print(f'  всего слотов из dr: {100*tsl:.1f}%; потолок палитры ≤~30%: {"ок" if allpass else "ПРЕВЫШЕН"}')
        cnt = collections.Counter(f for t in o for f in t['f'] if f.startswith('dr/')); items = r['drItems']
        print(f'достижимость dr: выбрано {sum(1 for f in items if cnt[f])} из {len(items)} = {100*sum(1 for f in items if cnt[f])/max(1,len(items)):.1f}%; не выбраны: {[f for f in items if not cnt[f]][:12]}')
        if items:
            mean = sum(cnt[f] for f in items) / len(items); print(f'  частоты: среднее {mean:.1f}, макс {max(cnt[f] for f in items)}, файлов с частотой >3× среднего: {sum(1 for f in items if cnt[f] > 3*mean)}')
            byc = collections.defaultdict(list)
            for f in items: byc[f.split('/')[1].split('_')[0]].append(f)
            print('  по ролям (выбрано/всего): ' + ', '.join(f'{c} {sum(1 for f in fs if cnt[f])}/{len(fs)}' for c, fs in byc.items()))
        bt = collections.defaultdict(list)
        for t in o: bt[t['top']].append((t['drI']['n'] if t['drI'] else 0) / max(1, len(t['f'])))
        print('доля файлов dr по профилю (топ-профиль генома): ' + ', '.join(f'{k} {100*sum(v)/len(v):.0f}% (n={len(v)})' for k, v in sorted(bt.items())))
        d2 = collections.Counter(q for t in o for q in set(x[1] for x in t['dr2'])); d2r = collections.Counter((x[0], x[1]) for t in o for x in t['dr2'])
        print('треков с синт-инструментом dr2 (по роли пресета): ' + (', '.join(f'{k} {100*v/n:.0f}%' for k, v in d2.most_common()) or 'нет'))
        print('  по ролям: ' + ', '.join(f'{k[0]}:{k[1]}={v}' for k, v in sorted(d2r.items())))
        print(f'  треков хотя бы с одним: {100*sum(1 for t in o if t["dr2"])/n:.0f}%')
        ix = json.load(open(os.path.join(ROOT, 'lib', 'dr2', 'index.json')))['inst']; zall = {'dr2/' + z['f']: k for k, v in ix.items() for z in v['zones']}; zc = collections.Counter(f for t in o for f in t['fz'] if f in zall)
        print(f'зоны dr2 (по ВСЕМ слоям стеков): сыграно {len(zc)} из {len(zall)} = {100*len(zc)/len(zall):.0f}%; инструментов {len({zall[f] for f in zc})} из {len(ix)}; не задеты: {sorted(k for k in ix if k not in {zall[f] for f in zc})}')
    if lp:
        import statistics as st
        print('петли dr2 (размах = макс/мин RMS 100 мс по петле; стык = RMS 0,22 с конец/начало), до → после выравнивания:')
        by = collections.defaultdict(list)
        for q in lp:
            if q['r']: by[q['k']].append(q['r'])
        for k, v in by.items():
            ap = [x for x in v if x['applied']]
            print(f'  {k:5s} зон {len(v):2d}, выровнено {len(ap):2d}: размах макс {max(x["before"]["sw"] for x in v):.1f}→{max(x["after"]["sw"] for x in v):.1f} (мед {st.median(x["before"]["sw"] for x in v):.1f}→{st.median(x["after"]["sw"] for x in v):.1f}), стык макс {max(x["before"]["wr"] for x in v):.1f}→{max(x["after"]["wr"] for x in v):.1f} (мед {st.median(x["before"]["wr"] for x in v):.1f}→{st.median(x["after"]["wr"] for x in v):.1f})')
if IDENT:
    old = '/dev/shm/old_app'; shutil.rmtree(old, ignore_errors=True); os.makedirs(old)
    open(f'{old}/index.html', 'wb').write(subprocess.run(['git', 'show', 'HEAD:app/index.html'], cwd=os.path.join(HERE, '..'), capture_output=True).stdout)
    for d in os.listdir(ROOT):
        if d != 'index.html' and not os.path.exists(f'{old}/{d}'): os.symlink(os.path.abspath(os.path.join(ROOT, d)), f'{old}/{d}')
    JSG = """async([pr,seed])=>{const r=await TSL.generate(pr,{seed,noStore:true});const h=async(a)=>{const d=await crypto.subtle.digest('SHA-256',a.buffer.slice(a.byteOffset,a.byteOffset+a.byteLength));return Array.from(new Uint8Array(d)).map(x=>x.toString(16).padStart(2,'0')).join('').slice(0,16)};return{h:(await h(r.L))+(await h(r.R)),line:r.info.line,drI:r.info.dr||null}}"""
    cases = [('trap', 5), ('dark phonk 808', 11), ('soft lofi chill', 21), ('', 33)]
    def run(root, mode):
        s = serve(root); res = []
        with sync_playwright() as p:
            b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox'])
            for pr, sd in cases:
                ctx = b.new_context(); base = f'http://127.0.0.1:{s.server_port}'
                ctx.add_init_script(f"window.TS_LIB_BASE='{base}/lib/'" + (";window.TS_LIB_OFF=true" if mode == 'off' else ''))
                if mode == 'no404': ctx.route('**/lib/dr/**', lambda r: r.fulfill(status=404, body='')); ctx.route('**/lib/dr2/**', lambda r: r.fulfill(status=404, body=''))
                pg = ctx.new_page(); pg.on('pageerror', lambda e: print('PAGE ERROR', str(e)[:200])); pg.goto(base + '/index.html'); pg.wait_for_function('window.TSL', timeout=30000)
                res.append(pg.evaluate(JSG, [pr, sd])); ctx.close()
            b.close()
        s.shutdown(); return res
    t0 = time.time(); ok = True
    for mode in ('off', 'no404'):
        ro = run(old, mode); rn = run(ROOT, mode)
        for (pr, sd), a, c in zip(cases, ro, rn):
            same = a['h'] == c['h'] and a['line'] == c['line']; ok &= same; print(f'  [{mode}] {pr or "free"} seed {sd}: {"ПОБИТОВО РАВНО" if same else "ОТЛИЧАЕТСЯ"} ({a["h"]})')
    rn = run(ROOT, 'on'); ro = run(old, 'on')
    for (pr, sd), a, c in zip(cases, ro, rn): print(f'  [dr включён] {pr or "free"} seed {sd}: {"отличается от старого (ожидаемо)" if a["h"] != c["h"] else "равно старому"}; dr в треке: {c["drI"]}')
    shutil.rmtree(old, ignore_errors=True); print('ИТОГ идентичности без dr/dr2:', 'OK' if ok else 'ПРОВАЛ', f'({time.time()-t0:.0f} с)')
