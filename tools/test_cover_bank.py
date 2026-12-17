#!/usr/bin/env python3
"""Проверка ИИ-банка обложек (app/lib/covers + app/lib/nc/cover.js) в headless Chrome, всё в /dev/shm.
30 треков (12 профилей, свои сиды; события синтетические, как у TSL.lastEvents): >= 25 разных картинок, настроение банка в наборе профиля >= 70 %,
сборка (кроп+перекраска+зерно) <= 1 с, повтор сид+вариант = та же картинка, «Другая обложка» = другая, синхронный draw после прогрева, название по флажку,
без сети/индекса -> прежняя рисованная (style != 'ai'), история 30 (нет повторов подряд). Образцы: /dev/shm/cover_bank_samples/.
Запуск: python3 tools/test_cover_bank.py [папка_образцов=/dev/shm/cover_bank_samples] [папка_банка=app/lib/covers]"""
import sys, os, json, base64, threading, http.server, functools, io
from playwright.sync_api import sync_playwright
from PIL import Image
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app')
SAMP = sys.argv[1] if len(sys.argv) > 1 else '/dev/shm/cover_bank_samples'
os.makedirs(SAMP, exist_ok=True)
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a, **k): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=ROOT)); threading.Thread(target=srv.serve_forever, daemon=True).start()
PORT = srv.server_port; ORIGIN = f'http://127.0.0.1:{PORT}'; BASE = ORIGIN + '/lib/covers/'
PROFS = ['darkphonk', 'drill', 'rage', 'glitchcore', 'hyperpop', 'plugg', 'lofi', 'jump', 'cinematic', 'dnb', 'ambient', 'experimental']
res = []
def check(n, ok, info=''): res.append(bool(ok)); print(('OK   ' if ok else 'FAIL ') + n + ('  ' + str(info) if info != '' else ''), flush=True)

EV_JS = """(i)=>{const P=%s,pr=P[i%%P.length];let s=(i*7919+13)>>>0;const r=()=>{s=(Math.imul(s,1664525)+1013904223)>>>0;return s/4294967296;};
 const dur=60+r()*30,bpm=70+Math.round(r()*100),ev={seed:1000+i*37,dur,bpm,palette:{profile:pr,hue:Math.round(r()*360),glitch:r()},sections:[{name:'verse',t0:4,t1:dur*.4},{name:'hook',t0:dur*.4,t1:dur*.7},{name:'verse',t0:dur*.7,t1:dur}],kick:[],snare:[],hat:[],b808:[],lead:[],pad:[],arp:[]};
 const step=60/bpm/2;for(let t=4;t<dur;t+=step){if(r()<.5)ev.kick.push([t,.6+r()*.4]);if(r()<.3)ev.snare.push([t,.7]);if(r()<.7)ev.hat.push([t,.4]);if(r()<.2)ev.b808.push([t,.4,30+Math.floor(r()*8),.8]);if(r()<.3)ev.lead.push([t,.3,55+Math.floor(r()*14),.7]);}return ev;}""" % json.dumps(PROFS)
RUN_JS = """async([i,o])=>{const ev=(%s)(i),cv=document.createElement('canvas');const t0=performance.now();const m=await TSCover.bankDraw(cv,ev,o||{seed:ev.seed,variant:0,loc:o&&o.loc});const ms=performance.now()-t0;
 return {m:m&&{bank:m.bank,mood:m.bankMood,scene:m.kind,style:m.style,ms:m.ms,w:m.w},tot:Math.round(ms),prof:ev.palette.profile,bm:m?TSCover.bankPick(ev,{seed:ev.seed,variant:0}).mood:null,url:m?cv.toDataURL('image/jpeg',.82):null};}""" % EV_JS
BM = {'darkphonk': {'dark', 'cold', 'sodium'}, 'drill': {'cold', 'dark', 'sodium'}, 'rage': {'red', 'dark', 'glitchy'}, 'glitchcore': {'glitchy', 'red', 'dark'}, 'hyperpop': {'glitchy', 'dreamy', 'red'}, 'plugg': {'dreamy', 'sodium', 'cold'},
      'lofi': {'sodium', 'dreamy', 'cold'}, 'jump': {'red', 'glitchy', 'dark'}, 'cinematic': {'cold', 'dark', 'sodium'}, 'dnb': {'glitchy', 'cold', 'dark'}, 'ambient': {'dreamy', 'cold', 'dark'}, 'experimental': {'glitchy', 'dreamy', 'dark', 'cold', 'red', 'sodium'}}
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox'])
    def page(base):
        ctx = b.new_context(viewport={'width': 800, 'height': 800}); ctx.add_init_script(f"window.TS_COVER_BASE='{base}'"); pg = ctx.new_page(); errs = []
        pg.on('pageerror', lambda e: errs.append(str(e))); pg.goto(ORIGIN + '/lib/CREDITS.txt'); pg.add_script_tag(path=os.path.join(ROOT, 'lib/nc/cover.js')); return pg, errs
    pg, errs = page(BASE)
    out = []
    for i in range(30): out.append(pg.evaluate(RUN_JS, [i, None]))
    ok = [o for o in out if o['m']]; check('банк отдал картинку для 30/30 треков', len(ok) == 30, len(ok))
    ids = [o['m']['bank'] for o in ok]; check('>= 25 разных картинок из 30', len(set(ids)) >= 25, len(set(ids)))
    mm = sum(o['m']['mood'] in BM[o['prof']] for o in ok); check('настроение совпадает с профилем >= 70 %', mm >= 21, f'{mm}/30')
    asm = [o['m']['ms'] for o in ok]; tot = [o['tot'] for o in ok]; check('сборка (кроп+перекраска+зерно) <= 1 с', max(asm) <= 1000, f'медиана {sorted(asm)[15]} мс, макс {max(asm)} мс; с загрузкой макс {max(tot)} мс')
    check('нет повторов подряд (история)', all(a != b for a, b in zip(ids, ids[1:])))
    again = pg.evaluate(RUN_JS, [3, None]); check('повтор того же сида = та же картинка', again['m']['bank'] == out[3]['m']['bank'], again['m']['bank'])
    nxt = pg.evaluate("""async()=>{const ev=(%s)(3),cv=document.createElement('canvas');const a=await TSCover.bankDraw(cv,ev,{seed:ev.seed,variant:0}),b=await TSCover.bankDraw(cv,ev,{seed:ev.seed,variant:1});return [a.bank,b.bank];}""" % EV_JS)
    check('«Другая обложка» (вариант+1) = другая картинка', nxt[0] != nxt[1], nxt)
    sy = pg.evaluate("""()=>{const ev=(%s)(3),cv=document.createElement('canvas'),r=TSCover.draw(cv,ev,{seed:ev.seed,variant:0});return {style:r.style,bank:r.bank};}""" % EV_JS)
    check('draw() после прогрева сразу даёт ИИ-обложку', sy['style'] == 'ai', sy)
    # текст по флажку: пиксели в нижней части отличаются
    d = pg.evaluate("""async()=>{const ev=(%s)(5),a=document.createElement('canvas'),b=document.createElement('canvas');await TSCover.bankDraw(a,ev,{seed:ev.seed,variant:0});await TSCover.bankDraw(b,ev,{seed:ev.seed,variant:0,text:'Vellichor'});
      const f=(c)=>c.getContext('2d').getImageData(0,c.height*.85,c.width,c.height*.12).data;const x=f(a),y=f(b);let n=0;for(let i=0;i<x.length;i+=4)if(Math.abs(x[i]-y[i])>40)n++;const top=(c)=>c.getContext('2d').getImageData(0,0,c.width,c.height*.5).data;const u=top(a),v=top(b);let m=0;for(let i=0;i<u.length;i+=4)if(Math.abs(u[i]-v[i])>8)m++;return [n,m];}""" % EV_JS)
    check('название рисуется только по флажку (внизу), верх не тронут', d[0] > 300 and d[1] == 0, d)
    # перекраска ~30 %: цвет палитры трека заметно сдвигает картинку, но не заменяет
    rc = pg.evaluate("""async()=>{const ev=(%s)(6),a=document.createElement('canvas'),b=document.createElement('canvas'),c=document.createElement('canvas');await TSCover.bankDraw(a,ev,{seed:ev.seed,variant:0,mix:0});await TSCover.bankDraw(b,ev,{seed:ev.seed,variant:0});await TSCover.bankDraw(c,ev,{seed:ev.seed,variant:0,mix:1});
      const g=(q)=>q.getContext('2d').getImageData(0,0,q.width,q.height).data,A=g(a),B=g(b),C=g(c);let d1=0,d2=0,n=0;for(let i=0;i<A.length;i+=40){d1+=Math.abs(A[i]-B[i])+Math.abs(A[i+1]-B[i+1])+Math.abs(A[i+2]-B[i+2]);d2+=Math.abs(A[i]-C[i])+Math.abs(A[i+1]-C[i+1])+Math.abs(A[i+2]-C[i+2]);n++;}return [d1/n,d2/n];}""" % EV_JS)
    check('перекраска ~30 %: сдвиг 0 < d(30 %) < d(100 %)', 0 < rc[0] < rc[1], [round(x, 1) for x in rc])
    # локация клипа -> сцена
    sc = pg.evaluate("""async()=>{const o=[];for(const [loc,n] of [[11,41],[1,42],[10,43],[12,44]]){const ev=(%s)(n),cv=document.createElement('canvas');const m=await TSCover.bankDraw(cv,ev,{seed:ev.seed,variant:0,loc});o.push([loc,m.kind]);}return o;}""" % EV_JS)
    print('сцены по локации клипа', sc)
    # tall (9:16)
    tl = pg.evaluate("""async()=>{const ev=(%s)(7),cv=document.createElement('canvas');const m=await TSCover.bankDraw(cv,ev,{seed:ev.seed,variant:2,tall:true});return [cv.width,cv.height,m.ms];}""" % EV_JS)
    check('кадр 9:16 = 1080x1920, <= 1 с', tl[:2] == [1080, 1920] and tl[2] <= 1000, tl)
    check('ошибок страницы нет', not errs, errs[:2])
    # образцы
    for k, i in enumerate([0, 4, 8, 12, 20, 25]):
        o = out[i]; Image.open(io.BytesIO(base64.b64decode(o['url'].split(',')[1]))).save(f"{SAMP}/{k}_{o['prof']}_{o['m']['mood']}_{o['m']['scene']}.jpg", quality=88)
    ims = [Image.open(f"{SAMP}/{f}").resize((360, 360)) for f in sorted(os.listdir(SAMP)) if f[0].isdigit() and f.endswith('.jpg')]
    sh = Image.new('RGB', (360 * 3, 360 * 2)); [sh.paste(im, ((j % 3) * 360, (j // 3) * 360)) for j, im in enumerate(ims[:6])]; sh.save(SAMP + '/sheet.jpg', quality=88)
    pg.context.close()
    # без сети: индекс недоступен
    for nm, base in (('нет сервера', 'http://127.0.0.1:9/covers/'), ('индекса нет (404)', ORIGIN + '/lib/nope/')):
        pg2, e2 = page(base)
        r = pg2.evaluate("""async()=>{const ev=(%s)(2),cv=document.createElement('canvas');const t0=performance.now();const r=TSCover.draw(cv,ev,{seed:ev.seed,variant:0});await new Promise(k=>setTimeout(k,1500));
          const px=cv.getContext('2d').getImageData(10,10,4,4).data[0];return {style:r.style,ms:Math.round(performance.now()-t0),w:cv.width,bank:r.bank||null,px};}""" % EV_JS)
        check(f'{nm}: откат на рисованную, без ошибок', r['style'] != 'ai' and r['w'] == 1080 and not e2 and r['bank'] is None, r)
        pg2.context.close()
    # выключатель
    pg3, e3 = page(BASE); r = pg3.evaluate("""async()=>{const ev=(%s)(9),cv=document.createElement('canvas');const m=await TSCover.bankDraw(cv,ev,{seed:ev.seed,variant:0,bank:false});localStorage.setItem('ts_cbank','0');const q=TSCover.draw(cv,ev,{seed:ev.seed,variant:0});return [m,q.style];}""" % EV_JS)
    check('выключатель (bank:false / ts_cbank=0) -> рисованная', r[0] is None and r[1] != 'ai', r)
    b.close()
print(f'\n{sum(res)}/{len(res)} OK'); sys.exit(0 if all(res) else 1)
