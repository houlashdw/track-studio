#!/usr/bin/env python3
"""v62: режим «Простой» (opts.simple): мало звуков, один тембр мелодии, аранжировка вычитанием.
Пары «обычный / простой» (тот же сид и жанр, ~24 трека по жанрам): файлов на трек, мелодических ролей, разных тембров, одновременных источников в хуке,
плоскостность спектра середины (300–3000 Гц) в хуке («каша»), LUFS/пик/клипы/хук > остального; UI-тумблер (ts_simple); образцы 25 с.
Запуск: python3 tools/test_simple.py [OUT=/home/claude/simple/out] [--n 24] [--samples 4] [--quick]"""
import sys, os, json, base64, subprocess, threading, http.server, functools, statistics, time
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..', 'app')
a = sys.argv[1:]; arg = lambda k, d=None: a[a.index(k) + 1] if k in a else d
OUT = next((x for x in a if not x.startswith('--') and (a.index(x) == 0 or not a[a.index(x) - 1].startswith('--'))), '/home/claude/simple/out'); os.makedirs(OUT, exist_ok=True)
QUICK = '--quick' in a; NT = 8 if QUICK else int(arg('--n', 24)); NS = int(arg('--samples', 4))
from playwright.sync_api import sync_playwright
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *x, **k): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=ROOT)); threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f'http://127.0.0.1:{srv.server_port}/index.html'; LIBU = f'http://127.0.0.1:{srv.server_port}/lib/'
bad = []
def chk(ok, msg):
    if not ok: bad.append(msg); print('  FAIL', msg, flush=True)
    return ok
GEN = """async([genre,seed,simple,win])=>{const r=await TSL.generate('',{seed,genre,simple,noStore:true,poly:true});const SR=TSL.SR,I=r.info;
 const hk=I.secs.filter(s=>s.name==='hook'),h0=hk[0];let t0=Math.max(0,h0.t0-(win?6:0)),t1=h0.t1; if(win){t1=Math.min(r.L.length/SR,t0+25)}
 const secs=I.secs.map(s=>{let a=0,n=0;for(let i=Math.floor(s.t0*SR);i<Math.min(r.L.length,Math.floor(s.t1*SR));i+=3){a+=r.L[i]*r.L[i]+r.R[i]*r.R[i];n++}return{name:s.name,db:10*Math.log10(a/Math.max(1,n)+1e-12)}});
 let clip=0;for(let i=0;i<r.L.length;i+=5){if(Math.abs(r.L[i])>=.999||Math.abs(r.R[i])>=.999)clip++}
 const hd=secs.filter(s=>s.name==='hook').map(s=>s.db),rd=secs.filter(s=>s.name!=='hook'&&s.name!=='break').map(s=>s.db);
 const i0=Math.floor(t0*SR),i1=Math.floor(t1*SR),n=i1-i0,b=new Int16Array(win?n*2:Math.floor(n/2));
 if(win){for(let i=0;i<n;i++){b[2*i]=Math.max(-1,Math.min(1,r.L[i0+i]))*32767;b[2*i+1]=Math.max(-1,Math.min(1,r.R[i0+i]))*32767}}else{for(let i=0;i<b.length;i++)b[i]=Math.max(-1,Math.min(1,(r.L[i0+2*i]+r.R[i0+2*i])*.5))*32767}
 let s='';const u=new Uint8Array(b.buffer);for(let i=0;i<u.length;i+=8192)s+=String.fromCharCode.apply(null,u.subarray(i,i+8192));
 return{lufs:I.lufs,peak:I.peak,clip,hookGt:hd.length&&rd.length?hd.reduce((x,y)=>x+y,0)/hd.length>rd.reduce((x,y)=>x+y,0)/rd.length:null,files:I.nFiles,tyN:I.tyN,roles:I.tyNames,poly:I.poly,bpm:I.bpm,pid:I.pid,ms:I.ms,sr:SR,win:!!win,pcm:btoa(s)}}"""
def flat(p, sr):
    x = np.frombuffer(base64.b64decode(p), dtype=np.int16).astype(np.float32) / 32768; N = 4096; w = np.hanning(N); f = np.fft.rfftfreq(N, 1 / sr); m = (f >= 300) & (f <= 3000); v = []
    for i in range(0, len(x) - N, N // 2):
        P = np.abs(np.fft.rfft(x[i:i + N] * w))[m] ** 2 + 1e-12
        if P.sum() > 1e-4: v.append(np.exp(np.mean(np.log(P))) / np.mean(P))
    return float(np.mean(v)) if v else 0
rows = []
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox'])
    ctx = b.new_context(viewport={'width': 420, 'height': 900}); ctx.add_init_script(f"window.TS_LIB_BASE='{LIBU}'"); pg = ctx.new_page(); pg.on('pageerror', lambda e: print('PAGE ERROR', str(e)[:200])); pg.goto(URL); pg.wait_for_function('!!window.TSL', timeout=60000)
    ids = pg.evaluate('TSL.GEN_IDS'); gl = [ids[(i * 5 + 1) % len(ids)] for i in range(NT)]
    for i, g in enumerate(gl):
        seed = 1000 + 37 * i; samp = i < NS; row = {'g': g, 'seed': seed}
        for tag, sm in (('n', False), ('s', True)):
            r = pg.evaluate(GEN, [g, seed, sm, samp]); pc = r.pop('pcm'); sr = r['sr']
            if samp:
                raw = base64.b64decode(pc); fn = os.path.join(OUT, f'{i}_{g}_{tag}.mp3'); subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-f', 's16le', '-ar', str(sr), '-ac', '2', '-i', '-', '-b:a', '96k', fn], input=raw, check=True)
                r['flat'] = 0; x = np.frombuffer(raw, dtype=np.int16).reshape(-1, 2).mean(1); r['flat'] = flat(base64.b64encode(x.astype(np.int16).tobytes()).decode(), sr)
            else: r['flat'] = flat(pc, sr / 2)
            row[tag] = r
        rows.append(row); print(f"{i:2d} {g:14s} files {row['n']['files']:>3}->{row['s']['files']:>2} tim {row['n']['tyN']}->{row['s']['tyN']} poly {row['n']['poly']}->{row['s']['poly']} flat {row['n']['flat']:.3f}->{row['s']['flat']:.3f} lufs {row['s']['lufs']}", flush=True)
    # UI
    chk(pg.evaluate("!!document.querySelector('#gnSimple')"), 'нет тумблера #gnSimple'); t0 = pg.evaluate("document.querySelector('#gnSimple').getAttribute('aria-pressed')"); chk(t0 == 'true', 'по умолчанию «Простой» не включён в потоке жанров')
    pg.click('#gnSimple'); chk(pg.evaluate("localStorage.getItem('ts_simple')") == '0' and pg.evaluate("document.querySelector('#gnSimple').getAttribute('aria-pressed')") == 'false', 'тумблер не выключил'); pg.click('#gnSimple'); chk(pg.evaluate("localStorage.getItem('ts_simple')") == '1', 'тумблер не включил')
    # детерминизм и повторяемость
    d1 = pg.evaluate(GEN, ['trap', 4242, True, False]); d2 = pg.evaluate(GEN, ['trap', 4242, True, False]); chk(d1['pcm'] == d2['pcm'], 'простой режим не детерминирован по сиду')
    # без опции — как раньше (тот же сид/жанр без simple = обычный)
    o1 = pg.evaluate(GEN, ['trap', 4242, False, False]); o2 = pg.evaluate("async()=>{const r=await TSL.generate('',{seed:4242,genre:'trap',noStore:true,poly:true});return r.info.nFiles}"); chk(o1['files'] == o2, 'без simple файлов другое число')
    ctx.close(); b.close()
S = lambda k, t: [r[t][k] for r in rows]; m = lambda x: round(statistics.mean(x), 2)
rep = {k: {'normal': m(S(k, 'n')), 'simple': m(S(k, 's'))} for k in ('files', 'tyN', 'poly', 'flat', 'lufs', 'peak')}
rep['files_minmax_simple'] = [min(S('files', 's')), max(S('files', 's'))]; rep['clips'] = [sum(S('clip', 'n')), sum(S('clip', 's'))]; rep['hook>rest'] = [sum(1 for x in S('hookGt', 'n') if x), sum(1 for x in S('hookGt', 's') if x)]; rep['ms'] = [m(S('ms', 'n')), m(S('ms', 's'))]
rep['roles_simple'] = {x: S('roles', 's').count(x) for x in set(S('roles', 's'))}
print(json.dumps(rep, ensure_ascii=False, indent=1)); json.dump({'rows': [{k: ({kk: vv for kk, vv in v.items()} if isinstance(v, dict) else v) for k, v in r.items()} for r in rows], 'rep': rep}, open(os.path.join(OUT, 'report.json'), 'w'), ensure_ascii=False)
chk(rep['files']['simple'] <= 11, f"файлов у простого >{rep['files']['simple']}"); chk(rep['files']['simple'] < rep['files']['normal'] * .5, 'файлов не вдвое меньше'); chk(rep['tyN']['simple'] <= 2.5, 'тембров мелодии много')
chk(rep['clips'][1] == 0, 'клиппинг в простом'); chk(rep['hook>rest'][1] >= len(rows) - 1, 'хук не громче остального'); chk(rep['lufs']['simple'] > -13 and rep['peak']['simple'] < 0.0, 'LUFS/пик вне нормы')
print('ПРОВАЛЫ:', bad if bad else 'нет'); sys.exit(1 if bad else 0)
