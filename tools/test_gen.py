#!/usr/bin/env python3
"""v60: «Создать без подсказки» — жанры (Авто / Новое / список), «Ещё», уникальность по истории.
(a) UI: Создать без текста -> трек; Ещё -> другой трек; выбор жанра запоминается; «свой запрос» -> старый путь; 0 запросов к modal.run
(b) 30 нажатий «Авто» (план без аудио, история как в приложении): покрытие жанров, нет повтора жанра в окне 3, расстояние отпечатков к последним 20, «игрушки» по мирам (логика coh_probe.js), полный рендер подвыборки (LUFS/TP/клипы/хук > остального)
(c) каждый жанр один раз (сид 1): темп в диапазоне рецепта, маркеры рецепта (ДНК кика, брейк-нарезка, ударные на сетке), нет NaN, ЛУФС/пик
(d) явная подсказка: 5 старых подсказок побитово равны origin/main (--base ПАПКА с index.html старой версии, lib/smp — ссылки)
(e) повтор seed N: тот же жанр/гибрид и то же аудио (spec.gen)
Запуск: python3 tools/test_gen.py [OUT=/dev/shm/gen_out] [--base /dev/shm/gen_base] [--quick] [--only a,b,c,d,e] [--samples DIR]
Нужны playwright, numpy, ffmpeg (для --samples); Chrome: /usr/bin/google-chrome или $CHROME."""
import sys, os, json, base64, re, subprocess, threading, http.server, functools, random, statistics, time
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..', 'app')
a = sys.argv[1:]; arg = lambda k, d=None: a[a.index(k) + 1] if k in a else d
pos = [x for x in a if not x.startswith('--') and (a.index(x) == 0 or not a[a.index(x) - 1].startswith('--') or a[a.index(x) - 1] in ('--quick',))]
OUT = (pos[0] if pos else '/dev/shm/gen_out'); os.makedirs(OUT, exist_ok=True)
BASE = arg('--base'); QUICK = '--quick' in a; ONLY = (arg('--only') or 'a,b,c,d,e').split(','); SAMPLES = arg('--samples')
from playwright.sync_api import sync_playwright
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *x, **k): pass
def serve(root):
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=root)); threading.Thread(target=srv.serve_forever, daemon=True).start(); return srv
SRV = serve(ROOT); URL = f'http://127.0.0.1:{SRV.server_port}/index.html'; LIBU = f'http://127.0.0.1:{SRV.server_port}/lib/'
bad = []; rep = {}
def chk(ok, msg):
    if not ok: bad.append(msg); print('  FAIL', msg, flush=True)
    return ok
HASH = """(L,R)=>{let h=2166136261,nan=0;for(let i=0;i<L.length;i+=7){const a=L[i],b=R[i];if(!isFinite(a)||!isFinite(b))nan++;h=Math.imul(h^(Math.round(a*3e4)|0),16777619);h=Math.imul(h^(Math.round(b*3e4)|0),16777619)}return [h>>>0,nan]}"""
GEN_JS = """async([pr,seed,genre,store])=>{const H=%s;const o={seed,noStore:!store};if(genre)o.genre=genre;const r=await TSL.generate(pr,o);const [h,nan]=H(r.L,r.R);
 const SR=TSL.SR,secs=r.info.secs.map(s=>{let a=0,n=0;for(let i=Math.floor(s.t0*SR);i<Math.min(r.L.length,Math.floor(s.t1*SR));i+=3){a+=r.L[i]*r.L[i]+r.R[i]*r.R[i];n++}return{name:s.name,db:10*Math.log10(a/Math.max(1,n)+1e-12)}});
 let clip=0;for(let i=0;i<r.L.length;i+=5){if(Math.abs(r.L[i])>=.999||Math.abs(r.R[i])>=.999)clip++}
 const hk=secs.filter(s=>s.name==='hook').map(s=>s.db),rest=secs.filter(s=>s.name!=='hook'&&s.name!=='break').map(s=>s.db);
 return{hash:h,nan,clip,lufs:r.info.lufs,peak:r.info.peak,line:r.info.line,gen:r.info.gen,bpm:r.info.bpm,ms:r.info.ms,samples:r.info.samples,hookGt:hk.length&&rest.length?(hk.reduce((x,y)=>x+y,0)/hk.length)>(rest.reduce((x,y)=>x+y,0)/rest.length):null,dur:r.info.dur,pid:r.info.pid,world:r.info.gen?r.info.gen.world:null,secs:r.info.secs}}""" % HASH
def newpage(b, url=URL, lib=LIBU, init=None):
    ctx = b.new_context(viewport={'width': 420, 'height': 900}); ctx.add_init_script(f"window.TS_LIB_BASE='{lib}'")
    if init: ctx.add_init_script(init)
    pg = ctx.new_page(); pg.on('pageerror', lambda e: print('PAGE ERROR', str(e)[:200])); pg.goto(url); pg.wait_for_function('!!window.TSL', timeout=60000); return ctx, pg
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox'])
    # ---------- (a) UI ----------
    if 'a' in ONLY:
        print('== (a) UI без подсказки ==', flush=True)
        ctx, pg = newpage(b); modal = []; pg.on('request', lambda r: modal.append(r.url) if 'modal.run' in r.url else None)
        pg.wait_for_function("document.querySelector('#gnSel') && document.querySelector('#gnSel').options.length>30", timeout=30000)
        chk(not pg.is_visible('#prompt'), 'поле подсказки видно по умолчанию'); chk(pg.is_visible('#gnSel') and pg.is_visible('#make') and pg.is_visible('#gnOwn'), 'нет селектора/кнопки')
        nopt = pg.evaluate("document.querySelector('#gnSel').options.length"); rep['a_options'] = nopt; chk(nopt >= 33, f'жанров в списке {nopt}-2 < 31')
        chk(pg.input_value('#gnSel') == 'new', 'по умолчанию не Новое (v61)')
        def press(sel='#make'):
            pg.evaluate("()=>{window.__prevLL=window.__lastLocal||0}"); t0 = time.time(); pg.click(sel)
            try: pg.wait_for_function("window.__lastLocal && window.__lastLocal!==window.__prevLL", timeout=90000)
            except Exception: print('TIMEOUT', pg.evaluate("()=>[(document.querySelector('#cloudMsg')||{}).textContent,document.body.className,document.querySelector('#make').disabled]")); raise
            return pg.evaluate("()=>({line:window.__lastLocal.line,gen:window.__lastLocal.gen,seed:window.__lastLocal.seed,name:document.querySelector('#gnName').textContent,acts:!document.querySelector('#gnActs').hidden})"), time.time() - t0
        r1, t1 = press(); chk(bool(r1['gen']) and r1['gen']['id'], 'нет жанра у первого трека'); chk(r1['acts'], 'нет кнопок Скачать/Ещё'); chk(r1['name'].startswith(('Жанр', 'Новое')), 'нет названия жанра в UI: ' + r1['name'])
        chk(r1['line'].startswith('жанр: '), 'строка без жанра'); pg.wait_for_function("!document.querySelector('#cloudSave').disabled", timeout=120000); chk(pg.is_enabled('#gnSave'), 'Скачать не включилась')
        r2, t2 = press('#gnMore'); chk(r2['seed'] != r1['seed'] and r2['gen']['id'] != r1['gen']['id'], f'«Ещё» дал тот же трек/жанр {r1["gen"]["id"]} -> {r2["gen"]["id"]}')
        rep['a_press'] = {'t1': round(t1, 1), 't2': round(t2, 1), 'g1': r1['gen']['id'], 'g2': r2['gen']['id']}
        pg.wait_for_function("!document.querySelector('#cloudSave').disabled", timeout=120000)
        pg.select_option('#gnSel', 'breakcore'); r3, _ = press(); chk(r3['gen']['id'] == 'breakcore' and r3['gen']['bpmR'][0] >= 160, 'выбор breakcore не сработал'); chk(pg.evaluate("localStorage.getItem('ts_genre')") == 'breakcore', 'жанр не сохранён')
        pg.wait_for_function("!document.querySelector('#cloudSave').disabled", timeout=120000)
        pg.reload(); pg.wait_for_function("document.querySelector('#gnSel') && document.querySelector('#gnSel').options.length>30", timeout=30000); chk(pg.input_value('#gnSel') == 'breakcore', 'после перезагрузки жанр не помнится')
        pg.select_option('#gnSel', 'new'); r4, _ = press(); chk(r4['gen']['hybrid'] and r4['name'].startswith('Новое'), 'Новое не дало гибрид: ' + r4['name']); rep['a_new'] = r4['name']
        pg.wait_for_function("!document.querySelector('#cloudSave').disabled", timeout=120000)
        pg.click('#gnOwn'); chk(pg.is_visible('#prompt'), 'свой запрос не открыл поле'); pg.fill('#prompt', 'phonk seed 555'); r5, _ = press(); chk(r5['gen'] is None and 'жанр:' not in r5['line'], 'свой запрос ушёл в жанры'); chk('555' in r5['line'], 'seed 555 не сработал')
        chk(not modal, f'запросы к modal.run: {modal[:2]}'); rep['a_modal'] = len(modal); ctx.close()
    # ---------- (b) 30 нажатий Авто ----------
    if 'b' in ONLY:
        print('== (b) 30 нажатий Авто ==', flush=True)
        ctx, pg = newpage(b); JS = open(os.path.join(HERE, 'coh_probe.js')).read(); rnd = random.Random(60); NB = 12 if QUICK else 30; seeds = rnd.sample(range(1, 99999), NB); pg.evaluate("()=>{window.__H=[]}"); rows = []
        for i in range(0, NB, 10): rows += pg.evaluate(JS, ['', seeds[i:i + 10], True, 'auto']); print(' ', len(rows), flush=True)
        gn = [r['gn'] for r in rows]; rep['b_distinct'] = len(set(gn)); rep['b_genres'] = gn
        viol = sum(1 for i in range(len(gn)) if gn[i] in gn[max(0, i - 3):i]); chk(viol == 0, f'повтор жанра в окне 3: {viol}'); chk(len(set(gn)) >= (9 if QUICK else 20), f'мало разных жанров {len(set(gn))}/{NB}')
        md = [r['md20'] for r in rows if r['md20'] is not None]; rep['b_md20'] = {'min': round(min(md), 3), 'med': round(statistics.median(md), 3), 'n': len(md)}; chk(min(md) >= .3, f'близкий трек в последних 20: min {min(md):.3f}')
        ctx2, pg2 = newpage(b); base = []; pg2.evaluate("()=>{window.__H=[]}")
        for i in range(0, NB, 10): base += pg2.evaluate(JS, ['', seeds[i:i + 10], True, None])
        mdb = [r['md20'] for r in base if r['md20'] is not None]; rep['b_md20_old_free'] = {'min': round(min(mdb), 3), 'med': round(statistics.median(mdb), 3)}; ctx2.close()
        TOY = {'flute', 'mallet', 'harp', 'pizz', 'horn', 'toyv', 'a_flute', 'a_mallet'}
        def toy(r): return any(k.split(':')[1] in TOY for k in r['kinds'])
        W = {}
        for r in rows: W.setdefault(r['world'] or 'none', []).append(toy(r))
        rep['b_toy_by_world'] = {k: {'n': len(v), 'toy%': round(100 * sum(v) / len(v), 1)} for k, v in W.items()}
        chk(not W.get('dark') or sum(W['dark']) == 0, f'игрушки в тёмном мире: {sum(W.get("dark", []))}/{len(W.get("dark", []))}')
        rep['b_bpm_buckets'] = len(set(int(r['bpm'] // 10) for r in rows)); rep['b_tr_mean'] = round(statistics.mean(r['tr'] for r in rows), 2); ctx.close()
        ctx, pg = newpage(b); R = []
        for sd in [11, 12, 13] if QUICK else [11, 12, 13, 14, 15, 16]:
            r = pg.evaluate(GEN_JS, ['', sd, 'auto', False]); R.append(r); chk(r['nan'] == 0 and r['clip'] == 0, f'{r["gen"]["id"]} s{sd}: nan {r["nan"]} clip {r["clip"]}'); chk(-13.5 < r['lufs'] < -8.5 and r['peak'] <= -.3, f'{r["gen"]["id"]}: LUFS {r["lufs"]:.1f} TP {r["peak"]:.1f}'); chk(r['hookGt'] is not False, f'{r["gen"]["id"]}: хук не громче')
        rep['b_render'] = [{'g': r['gen']['id'], 'lufs': round(r['lufs'], 1), 'tp': round(r['peak'], 1), 'hook>rest': r['hookGt'], 'ms': r['ms']} for r in R]; ctx.close()
    # ---------- (c) каждый жанр ----------
    if 'c' in ONLY:
        print('== (c) каждый жанр ==', flush=True)
        ctx, pg = newpage(b); ids = pg.evaluate("TSL.GEN_IDS"); rep['c_genres'] = len(ids); rows = {}
        KJS = """async([id,seed])=>{const T=TSL;await T.libInit();await T.smpInit();const GR=T.genPick(seed,[],id);const P=T.parsePrompt('');T.genApply(P,GR);const S=T.plan(P,seed,{pool:[],hist:[]});const E=T.compose(S);T.assign(E,S);const spb=S.spb;
 const st=E.drums.filter(e=>e.id==='kick').map(e=>Math.round((e.t%spb)/(spb/16))%16),cnt=new Array(16).fill(0);st.forEach(x=>cnt[x]++);
 const sn=E.drums.filter(e=>e.id==='snare'||e.id==='clap').map(e=>Math.round((e.t%spb)/(spb/16))%16),sc=new Array(16).fill(0);sn.forEach(x=>sc[x]++);
 return{kc:cnt,sc,nbrk:E.drums.filter(e=>e.id==='brk').length,brk:!!S.brk,brkg:!!S.brkg,bpm:S.bpm,dna:{kA:S.dna.kA,kB:S.dna.kB,sn:S.dna.sn,hb:S.dna.hb},world:S.genome.W?S.genome.W.id:null,aes:!!P.aes,perc:E.drums.filter(e=>e.id==='perc'||e.id==='perc2').length,bars:E.secs.reduce((s,x)=>s+Math.round((x.t1-x.t0)/spb),0)}}"""
        for gid in ids:
            rec = pg.evaluate("(i)=>TSL.GEN_R[i]", gid); k = pg.evaluate(KJS, [gid, 1]); r = pg.evaluate(GEN_JS, ['', 1, gid, False]); rows[gid] = (rec, k, r)
            bpm = r['bpm']; lo, hi = rec['bpm']; chk(lo - 1 <= bpm <= hi + 1, f'{gid}: bpm {bpm} вне {lo}–{hi}'); chk(r['nan'] == 0 and r['clip'] == 0, f'{gid}: NaN {r["nan"]} клипов {r["clip"]}'); chk(-14.5 < r['lufs'] < -8 and r['peak'] <= -.3, f'{gid}: LUFS {r["lufs"]:.1f} TP {r["peak"]:.1f}'); chk(r['hookGt'] is not False, f'{gid}: хук не громче остального')
            d = rec.get('dna') or {}
            if d.get('kA'):
                on = set(d['kA']) | set(d.get('kB') or d['kA']); tot = sum(k['kc']); inn = sum(k['kc'][s] for s in on); chk(tot > 0 and inn / tot >= .7, f'{gid}: кики на шагах рецепта {inn}/{tot}')
            if d.get('sn') and not rec.get('flags', {}).get('brkg'):
                tot = sum(k['sc']); inn = sum(k['sc'][s] for s in d['sn']); chk(tot > 0 and inn / tot >= .45, f'{gid}: снейр на шагах рецепта {inn}/{tot}')
            print(' ', gid, bpm, round(r['lufs'], 1), 'ms', r['ms'], flush=True)
        for gid in ('breakcore', 'dnb', 'jungle'):
            if gid in rows: rec, k, r = rows[gid]; chk(k['nbrk'] > 0 and k['brkg'], f'{gid}: нет нарезки брейка'); chk(any('brk_' in s for s in r['samples']), f'{gid}: brk_00.ogg не в сэмплах')
        if 'breakcore' in rows: chk(rows['breakcore'][2]['bpm'] >= 160, 'breakcore bpm < 160'); rep['c_breakcore'] = {'bpm': rows['breakcore'][2]['bpm'], 'nbrk': rows['breakcore'][1]['nbrk']}
        if 'brazil' in rows: kc = rows['brazil'][1]['kc']; chk(kc[0] > 0 and kc[3] > 0 and kc[6] > 0, 'brazil: нет кика 3-3-2'); rep['c_brazil'] = {'kicks': kc, 'perc': rows['brazil'][1]['perc']}
        if 'jersey' in rows: kc = rows['jersey'][1]['kc']; chk(kc[0] > 0 and kc[2] > 0 and kc[4] > 0, 'jersey: нет тройного кика 0-2-4'); rep['c_jersey'] = {'kicks': kc}
        # все рецепты: мир или закреплённые тембры
        for gid, (rec, k, r) in rows.items(): chk(bool(rec.get('world')), f'{gid}: нет мира')
        rep['c_bpm'] = {g: v[2]['bpm'] for g, v in rows.items()}; rep['c_lufs_range'] = [round(min(v[2]['lufs'] for v in rows.values()), 1), round(max(v[2]['lufs'] for v in rows.values()), 1)]; rep['c_ms'] = {'mean': round(statistics.mean(v[2]['ms'] for v in rows.values())), 'max': max(v[2]['ms'] for v in rows.values())}; ctx.close()
    # ---------- (d) явная подсказка = origin/main ----------
    if 'd' in ONLY and BASE:
        print('== (d) старые подсказки vs base ==', flush=True)
        srv2 = serve(BASE); u2 = f'http://127.0.0.1:{srv2.server_port}/index.html'; l2 = f'http://127.0.0.1:{srv2.server_port}/lib/'
        PR = [('dark trap', 31), ('soft lofi chill', 32), ('pixel chiptune', 33), ('jump', 34), ('тёмный трэп 140 bpm', 35)]; res = {}
        for tag, (url, lib) in (('new', (URL, LIBU)), ('old', (u2, l2))):
            ctx, pg = newpage(b, url, lib)
            for pr, sd in PR[:3 if QUICK else 5]:
                r = pg.evaluate("""async([pr,seed])=>{const H=%s;const r=await TSL.generate(pr,{seed,noStore:true});const [h,nan]=H(r.L,r.R);return{hash:h,nan,line:r.info.line}}""" % HASH, [pr, sd]); res.setdefault(pr, {})[tag] = r
            ctx.close()
        same = 0
        for pr, v in res.items(): ok = v['new']['hash'] == v['old']['hash'] and v['new']['line'] == v['old']['line']; same += ok; chk(ok, f'«{pr}» отличается от origin/main')
        rep['d_bitwise'] = f'{same}/{len(res)}'
    # ---------- (e) повтор seed N ----------
    if 'e' in ONLY:
        print('== (e) повтор сида ==', flush=True)
        ctx, pg = newpage(b); out = []
        for choice, sd in (('auto', 4242), ('new', 4343)):
            r1 = pg.evaluate(GEN_JS, ['', sd, choice, True]); pg.evaluate(GEN_JS, ['', sd + 1, 'auto', True]); pg.evaluate(GEN_JS, ['', sd + 2, 'auto', True]); r2 = pg.evaluate(GEN_JS, ['', sd, choice, True])
            chk(r1['hash'] == r2['hash'] and r1['gen']['id'] == r2['gen']['id'] and r1['gen']['name'] == r2['gen']['name'], f'повтор seed {sd} ({choice}) не совпал: {r1["gen"]["name"]} / {r2["gen"]["name"]}'); out.append({'choice': choice, 'name': r1['gen']['name'], 'same': r1['hash'] == r2['hash']})
        rep['e_replay'] = out; ctx.close()
    # ---------- примеры ----------
    if SAMPLES:
        print('== примеры ==', flush=True); os.makedirs(SAMPLES, exist_ok=True); ctx, pg = newpage(b)
        SJS = """async([genre,seed])=>{const r=await TSL.generate('',{seed,noStore:true,genre});const b=TSL.wavBlob(r.L,r.R),u=new Uint8Array(await b.arrayBuffer());let s='';for(let i=0;i<u.length;i+=32768)s+=String.fromCharCode.apply(null,u.subarray(i,i+32768));const hk=r.info.secs.find(x=>x.name==='hook');return{b64:btoa(s),hook:hk?hk.t0:0,name:r.info.gen.name,line:r.info.line,lufs:r.info.lufs}}"""
        PLAN = [('brazil', 7), ('breakcore', 7), ('opium', 7), ('jerk', 7), ('hoodtrap', 7), ('bitcrush', 7), ('rage', 7), ('jersey', 7), ('drift', 7), ('hyperpop', 7), ('new', 21), ('new', 22)]
        for g, sd in PLAN:
            r = pg.evaluate(SJS, [g, sd]); nm = re.sub(r'[^A-Za-z0-9_-]+', '_', r['name']).strip('_') or g; wav = f'/dev/shm/_s_{nm}.wav'; open(wav, 'wb').write(base64.b64decode(r['b64']))
            t0 = max(0, r['hook'] - 5); mp3 = os.path.join(SAMPLES, f'{("new_" if g == "new" else "") + nm}_s{sd}.mp3')
            subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-ss', f'{t0:.2f}', '-t', '25', '-i', wav, '-af', 'afade=t=in:d=0.05,afade=t=out:st=24.2:d=0.8', '-b:a', '128k', mp3], check=True); os.remove(wav); print(' ', mp3, flush=True)
        ctx.close()
    b.close()
print(json.dumps(rep, ensure_ascii=False, indent=1)); print('\nПРОВАЛЫ:' if bad else '\nВСЕ ПРОВЕРКИ OK'); [print(' -', x) for x in bad]; sys.exit(1 if bad else 0)
