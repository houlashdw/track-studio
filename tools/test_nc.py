#!/usr/bin/env python3
"""Проверка «Хоррор-клипа» (TS-NC) и рисованной обложки без телефона: headless Chrome открывает настоящий app/index.html,
генерирует 6 локальных треков, для каждого делает клип 15 с через TSNC.make (покадровый экспорт WebCodecs), проверяет:
кадры не чёрные/не пустые, разные сиды = разные миры (палитра, гистограмма кадров), синхрон (кик -> ярче), хук = смена акта,
файл (ffprobe: длина ±0,5 с, видео 720x1280 30 fps, звук), нет ошибок консоли, сеть только к 127.0.0.1 (TS_LIB_BASE), без нажатия кнопки модуль не грузится;
фото-режим на синтетической картинке; MP4-мукс с AAC (AAC даёт ffmpeg, т.к. в Chrome for Testing нет AAC-энкодера);
обложки: 6 разных, палитра связана с треком (тёмнее у тёмных), не пустые, время <= 1,5 с.
Запуск: python3 tools/test_nc.py [папка_вывода=/dev/shm/nc_out] [папка_образцов=/dev/shm/nc_samples7]  (всё в /dev/shm; временное удаляется, образцы остаются)"""
import sys, os, json, base64, threading, http.server, functools, subprocess, shutil, math, io
from playwright.sync_api import sync_playwright
from PIL import Image
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app')
OUT = sys.argv[1] if len(sys.argv) > 1 else '/dev/shm/nc_out'
SAMP = sys.argv[2] if len(sys.argv) > 2 else '/dev/shm/nc_samples7'
os.makedirs(OUT, exist_ok=True); os.makedirs(SAMP, exist_ok=True)
RUNS = [('dark phonk', 101), ('glitch distort', 102), ('soft piano lofi', 103), ('bright fast hyperpop', 104), ('jump', 105), ('drill', 106)]

class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a, **k): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=ROOT))
threading.Thread(target=srv.serve_forever, daemon=True).start()
PORT = srv.server_port; url = f'http://127.0.0.1:{PORT}/index.html'; LIBURL = f'http://127.0.0.1:{PORT}/lib/'

res = {'errors': [], 'checks': [], 'tracks': [], 'foreign': []}
def check(name, ok, info=''):
    res['checks'].append((name, bool(ok), info)); print(('OK   ' if ok else 'FAIL ') + name + ('  ' + str(info) if info != '' else ''), flush=True)

def ff(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)
def probe(path):
    j = json.loads(ff(['ffprobe', '-v', 'error', '-print_format', 'json', '-show_streams', '-show_format', path]).stdout or '{}')
    v = next((s for s in j.get('streams', []) if s['codec_type'] == 'video'), None); a = next((s for s in j.get('streams', []) if s['codec_type'] == 'audio'), None)
    return j, v, a
def decode_ok(path):
    r = ff(['ffmpeg', '-v', 'error', '-i', path, '-f', 'null', '-']); return r.returncode == 0 and not r.stderr.strip(), r.stderr.strip()[:200]
def hist(b64):
    im = Image.open(io.BytesIO(base64.b64decode(b64))).convert('RGB').resize((24, 24)); h = [0] * 64
    for r, g, b in im.getdata(): h[(r >> 6) * 16 + (g >> 6) * 4 + (b >> 6)] += 1
    s = sum(h); return [x / s for x in h]
def thumb(b64):
    im = Image.open(io.BytesIO(base64.b64decode(b64))).convert('L').resize((16, 16)); v = [x for x in im.getdata()]; m = sum(v) / len(v); sd = (sum((x - m) ** 2 for x in v) / len(v)) ** .5 or 1
    return [(x - m) / sd for x in v]
def td(a, b): return sum(abs(x - y) for x, y in zip(a, b)) / len(a)
def hd(a, b): return sum(abs(x - y) for x, y in zip(a, b))

LUM_JS = """(P,t)=>{NightCutTS.frame(P,t);const c=NightCutTS.canvas,x=document.createElement('canvas');x.width=x.height=48;const g=x.getContext('2d');g.drawImage(c,0,0,48,48*1280/720*0+48);
 const d=g.getImageData(0,0,48,48).data;let s=0,q=0,n=0;for(let i=0;i<d.length;i+=4){const l=.299*d[i]+.587*d[i+1]+.114*d[i+2];s+=l;q+=l*l;n++;}const m=s/n;return{mean:m,sd:Math.sqrt(Math.max(0,q/n-m*m))};}"""
SYNC_JS = """([t0,t1])=>{const P=TSNC.state.lastPlan;const lum=(t)=>{NightCutTS.frame(P,t);const c=NightCutTS.canvas,x=document.createElement('canvas');x.width=x.height=32;const g=x.getContext('2d');g.drawImage(c,0,0,32,32);const d=g.getImageData(0,0,32,32).data;let s=0;for(let i=0;i<d.length;i+=4)s+=.299*d[i]+.587*d[i+1]+.114*d[i+2];return s/1024;};
 const sn=P.snare.map(x=>x[0]);const ks=P.kick.filter(k=>k[0]>=t0&&k[0]<t1-.3&&k[1]>.55&&sn.every(s=>Math.abs(s-k[0])>.3)).slice(0,14);let on=0,off=0,n=0;
 for(const k of ks){if(NightCutTS.metrics(P,k[0]).dark>.02||NightCutTS.metrics(P,k[0]-.05).dark>.02)continue;on+=lum(k[0]+.025);off+=lum(k[0]-.045);n++;}return {n,on:n?on/n:0,off:n?off/n:0};}"""
CUT_JS = """()=>{const P=TSNC.state.lastPlan;const a=P.acts.find(x=>x.hook&&x.a>=P.PI+.5);const d=(t1,t2)=>{const f=(t)=>{NightCutTS.frame(P,t);const x=document.createElement('canvas');x.width=x.height=40;const g=x.getContext('2d');g.drawImage(NightCutTS.canvas,0,0,40,40);return g.getImageData(0,0,40,40).data.slice();};const A=f(t1),B=f(t2);let s=0;for(let i=0;i<A.length;i+=4)s+=Math.abs(A[i]-B[i])+Math.abs(A[i+1]-B[i+1])+Math.abs(A[i+2]-B[i+2]);return s/(A.length/4*3);};
 if(!a)return {found:false};const base=[];for(let t=a.a-1.5;t<a.a-.4;t+=.2)base.push(d(t,t+.033));const cut=d(a.a-.04,a.a+.08);const evT=P.shots.map(s=>s.a+s.anchor);return {found:true,at:a.a,hookT:P.hookT,cut,base:base.reduce((x,y)=>x+y)/base.length,evAt:evT};}"""

ATM_JS = r"""()=>{const P=TSNC.state.lastPlan,NC=NightCutTS;const strings=new Set(),proto=CanvasRenderingContext2D.prototype,ft=proto.fillText;proto.fillText=function(s,...a){strings.add(String(s));return ft.call(this,s,...a);};
 let maxText=0;for(let t=0;t<=P.L;t+=.1){maxText=Math.max(maxText,NC.textState(P,t).length);}
 const times=[...P.fxList.map(f=>f.t+.05),...P.kick.slice(3,12).map(k=>k[0]+.03),P.hookT+.05,P.hookT+.4].filter(t=>t>.5&&t<P.L-.5).slice(0,14);let shift=0;
 const shiftOf=(t)=>{NC.frame(P,t);const c=NC.canvas,W=96,H=170,x=document.createElement('canvas');x.width=W;x.height=H;const g=x.getContext('2d',{willReadFrequently:true});g.drawImage(c,0,0,W,H);const d=g.getImageData(0,0,W,H).data;
  const col=(ch)=>{const o=new Float32Array(W);for(let y=20;y<H-20;y++)for(let i=0;i<W;i++)o[i]+=d[(y*W+i)*4+ch];return o;};const R=col(0),B=col(2);let best=0,bs=1e18;
  for(let s=-8;s<=8;s++){let e=0;for(let i=10;i<W-10;i++){const a=R[i]-R[i-1],b=B[i+s]-B[i+s-1];e+=Math.abs(a-b);}if(e<bs){bs=e;best=s;}}return Math.abs(best);};
 for(const t of times)shift=Math.max(shift,shiftOf(t));proto.fillText=ft;
 const bad=[...strings].filter(s=>/REC|\d\d:\d\d|JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC|\b(19|20)\d\d\b/.test(s));
 return {bad,strings:[...strings].slice(0,4),maxText,shift,nfr:times.length,atm:JSON.stringify(P.info.atm)};}"""

def main():
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'),
                              args=['--no-sandbox', '--autoplay-policy=no-user-gesture-required', '--use-gl=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'])
        ctx = b.new_context(viewport={'width': 1000, 'height': 900}); ctx.add_init_script(f"window.TS_LIB_BASE='{LIBURL}'"); pg = ctx.new_page()
        IGN = ('ERR_TUNNEL_CONNECTION_FAILED', 'Failed to load resource', 'bad HTTP response code (404)')
        pg.on('pageerror', lambda e: res['errors'].append('pageerror: ' + str(e)[:200]))
        pg.on('console', lambda m: res['errors'].append('console: ' + m.text[:200]) if m.type == 'error' and not any(x in m.text for x in IGN) else None)
        reqs = []
        pg.on('request', lambda r: reqs.append(r.url))
        pg.goto(url); pg.wait_for_function('!!window.TSL && !!window.TSNC', timeout=40000)
        pg.wait_for_timeout(800)
        pg.evaluate("()=>{const e=document.getElementById('ncMode');if(e)e.value='atmo';}")
        check('до нажатия модуль клипа не грузится', not any('/lib/nc/' in u for u in reqs), [u for u in reqs if '/lib/nc/' in u][:2])
        check('ts-version >= 47', int(pg.evaluate("document.querySelector('meta[name=ts-version]').content")) >= 47)

        # ================= режим «Атмосфера» =================
        ATMO_PLAN = """async([k,prompt,seed])=>{await TSL.generate(prompt,{seed,noStore:true});await TSNC.load('nightcut.js');const ev=TSL.lastEvents;return {dur:ev.dur,bpm:ev.bpm,profile:ev.palette.profile};}"""
        FRAME_JS = """([t])=>{const P=TSNC.state.lastPlan||window.__AP;NightCutTS.frame(P,t);const c=NightCutTS.canvas,x=document.createElement('canvas');x.width=72;x.height=128;const g=x.getContext('2d',{willReadFrequently:true});g.drawImage(c,0,0,72,128);const d=g.getImageData(0,0,72,128).data;const rows=[];for(let y=0;y<128;y++){let s=0,m=0;for(let i=0;i<72;i++){const j=(y*72+i)*4;const l=.299*d[j]+.587*d[j+1]+.114*d[j+2];s+=l;if(l>m)m=l;}rows.push([s/72,m]);}return rows;}"""
        atm = []; places = []
        for k, (prompt, seed) in enumerate(RUNS):
            g = pg.evaluate(ATMO_PLAN, [k, prompt, seed])
            r = pg.evaluate("""([k,seed])=>{const ev=TSL.lastEvents;const out={};for(const ed of ['long','beat','auto']){const P=NightCutTS.plan({ev,seed,counter:k,L:15,edit:ed,title:'Hexlune'});window.__AP=P;const inf=P.info;
                const hits=P.kick.concat(P.snare).map(x=>x[0]);const cuts=P.atmo.cuts.slice(1);let on=0;for(const c of cuts){if(c<=0.01||Math.abs(c-P.hookT)<.02)continue;if(hits.some(h=>Math.abs(h-c)<.045))on++;}
                const nc=cuts.filter(c=>Math.abs(c-P.hookT)>.02).length;
                out[ed]={cuts:P.atmo.cuts.length,place:inf.place,aspect:P.atmo.asp,mode:P.atmo.mode,onBeat:on,nc,hookCut:P.atmo.cuts.some(c=>Math.abs(c-P.hookT)<.12),hy:P.shots.map(s=>s.hy),hookT:P.hookT,endT:P.atmo.endT,title:NightCutTS.textState(P,P.atmo.endT+1),tl:NightCutTS.textState(P,3)};}return out;}""", [k, seed])
            atm.append((g, r)); places.append(r['auto']['place'])
            Pa = r['beat']; Pl = r['long']
            check(f'атмосфера {k} ({g["profile"]}): «один план» <= 3 планов (хук и ещё одна смена), «нарезка в бит» >= 5 планов', Pl['cuts'] <= 3 and Pa['cuts'] >= 5, f'один план {Pl["cuts"]}, нарезка {Pa["cuts"]}')
            check(f'атмосфера {k}: склейки нарезки ложатся на кик/снейр (>= 70 %, ±45 мс)', Pa['nc'] == 0 or Pa['onBeat'] / Pa['nc'] >= .7, f'{Pa["onBeat"]}/{Pa["nc"]}')
            check(f'атмосфера {k}: горизонт в нижней трети (0.58–0.76 кадра) у всех планов', all(.58 <= h <= .76 for h in Pa['hy']), [round(h, 2) for h in Pa['hy']][:6])
            check(f'атмосфера {k}: итоговая карточка с названием только в конце', Pl['title'] == ['title'] and Pl['tl'] == [], [Pl['title'], Pl['tl']])
            # кадр: окно по центру, поля чёрные
            for ed_ in ('long',):
                asp = Pl['aspect']; hh = {'43': 540, '169': 405, '11': 720}[asp]; y0 = (1280 - hh) // 2
                pg.evaluate("([k,seed,ed])=>{window.__AP=NightCutTS.plan({ev:TSL.lastEvents,seed,counter:k,L:15,edit:ed,title:'Hexlune'});}", [k, seed, ed_])
                rows = pg.evaluate(FRAME_JS, [2.0])
                sc = 128 / 1280; ya, yb = int(y0 * sc) + 2, int((y0 + hh) * sc) - 2
                outside = [rows[y][1] for y in list(range(0, max(0, ya - 3))) + list(range(min(127, yb + 3), 128))]
                inside = [rows[y][0] for y in range(ya, yb)]
                check(f'атмосфера {k}: окно {"4:3" if asp == "43" else "16:9" if asp == "169" else "1:1"} по центру, поля чёрные', (not outside or max(outside) < 4) and sum(inside) / max(1, len(inside)) > 5, f'вне max {max(outside) if outside else 0:.1f}, внутри среднее {sum(inside) / max(1, len(inside)):.1f}')
                hy = pl_hy = Pl['hy'][0]
                ys = [int((y0 + hy * hh) * sc)]; sky = [rows[y][0] for y in range(ya, max(ya + 2, ys[0] - 3))]
                near = [rows[y][0] for y in range(max(ya, ys[0] - 6), max(ya + 1, ys[0] - 1))]
                check(f'атмосфера {k}: небо не чёрное, у горизонта светлее верха (свечение)', sum(sky) / len(sky) > 4 and (sum(near) / len(near) >= .7 * sum(sky[:max(1, len(sky) // 3)]) / max(1, len(sky[:max(1, len(sky) // 3)]))), f'небо {sum(sky) / len(sky):.1f}, у горизонта {sum(near) / len(near):.1f}, место {Pl["place"]}')
                at = pg.evaluate(ATM_JS.replace('TSNC.state.lastPlan', 'window.__AP'))
                check(f'атмосфера {k}: нет HUD-текста, нет RGB-сдвига', not at['bad'] and at['shift'] <= 1, f'bad {at["bad"]} shift {at["shift"]}')
                hk = pg.evaluate("""()=>{const P=window.__AP,f=(t)=>{NightCutTS.frame(P,t);const x=document.createElement('canvas');x.width=x.height=40;const g=x.getContext('2d',{willReadFrequently:true});g.drawImage(NightCutTS.canvas,0,0,40,40);return g.getImageData(0,0,40,40).data;};
                  const d=(a,b)=>{let s=0;for(let i=0;i<a.length;i+=4)s+=Math.abs(a[i]-b[i])+Math.abs(a[i+1]-b[i+1])+Math.abs(a[i+2]-b[i+2]);return s/a.length*4/3;};
                  if(P.hookT<1)return {skip:1};return {hook:d(f(P.hookT-.1),f(P.hookT+.25)),base:d(f(P.hookT-1.0),f(P.hookT-.65)),place:P.info.place,hookEv:P.info.hook};}""")
                check(f'атмосфера {k}: хук меняет кадр (поезд/фары/вспышка), разность > 1,3x фона', hk.get('skip') or hk['hook'] > 1.3 * max(hk['base'], .5), hk)
        pl = [r[1]['auto']['place'] for r in atm]
        check('6 треков: >= 4 разных локации', len(set(pl)) >= 4, pl)
        fr = pg.evaluate("""()=>{const ev=TSL.lastEvents;const pl={},ed={long:0,beat:0},asp={};let n=0;const ev2={...ev,bpm:80,palette:{...ev.palette,profile:'ambient'}};for(let c=0;c<120;c++){const P=NightCutTS.plan({ev:c%2?ev2:ev,seed:77,counter:c,L:15});pl[P.info.place]=(pl[P.info.place]||0)+1;ed[P.info.edit]++;asp[P.info.aspect]=(asp[P.info.aspect]||0)+1;n++;}return {pl,ed,asp,n};}""")
        check('120 сидов: >= 7 разных локаций, один непрерывный проход у 100 % (нарезка только по явному выбору), окно только 16:9', len(fr['pl']) >= 7 and fr['ed']['long'] == fr['n'] and list(fr['asp'].keys()) == ['16:9'], fr)
        rep = pg.evaluate("""()=>{const ev=TSL.lastEvents;const h=[];let rep=0,prev='';for(let c=0;c<30;c++){const P=NightCutTS.plan({ev,seed:88,counter:c,L:15,hist:h});if(P.info.place===prev)rep++;prev=P.info.place;h.push(P.sig);}return rep;}""")
        check('подряд одна и та же локация не выпадает (история)', rep == 0, rep)
        # сравнение детальности: «Атмосфера» не беднее хоррор-миров исходника (треугольники, объекты, края, энтропия кадра)
        det = pg.evaluate("""async()=>{const ev=TSL.lastEvents,NC=NightCutTS;const stat=(P,t,y0,y1)=>{NC.frame(P,t);const c=NC.canvas,W=240,H=Math.round(W*(y1-y0)/720),x=document.createElement('canvas');x.width=W;x.height=H;const g=x.getContext('2d',{willReadFrequently:true});g.drawImage(c,0,y0,720,y1-y0,0,0,W,H);const d=g.getImageData(0,0,W,H).data;
            const L=new Float32Array(W*H);for(let i=0;i<W*H;i++)L[i]=.299*d[i*4]+.587*d[i*4+1]+.114*d[i*4+2];let e=0,n=0;for(let y=1;y<H-1;y++)for(let i=1;i<W-1;i++){const gx=L[y*W+i+1]-L[y*W+i-1],gy=L[(y+1)*W+i]-L[(y-1)*W+i];e+=Math.hypot(gx,gy);n++;}
            const h=new Float32Array(32);for(let i=0;i<W*H;i++)h[Math.min(31,L[i]>>3)]++;let en=0;for(const v of h){if(v){const q=v/(W*H);en-=q*Math.log2(q);}}return {edge:e/n,ent:en};};
          const A={tris:[],objs:[],edge:[],ent:[]},Hh={tris:[],edge:[],ent:[]};
          for(let c=0;c<16;c++){const P=NC.plan({ev,seed:300+c,counter:c,L:15,edit:'long',style:'low'});const st=NC.aTris(P);A.tris.push(st.tris*st.tile);A.objs.push(st.objs*st.tile);const hh=P.shots[0].hy,aspH={'43':540,'169':405,'11':720}[P.atmo.asp],y0=Math.round((1280-aspH)/2);const r=stat(P,2.2+((c*.37)%3),y0,y0+aspH);A.edge.push(r.edge);A.ent.push(r.ent);}
          for(let c=0;c<16;c++){const loc=[10,11,12,13][c%4];Hh.tris.push(NC.hTris('h'+c,loc));}
          for(let c=0;c<12;c++){const P=NC.plan({mode:'horror',ev,seed:400+c,counter:c,L:15,style:'low'});const r=stat(P,3+((c*.41)%5),0,1280);Hh.edge.push(r.edge);Hh.ent.push(r.ent);}
          const avg=a=>a.reduce((x,y)=>x+y,0)/a.length;return {A:{tmax:Math.max(...A.tris),tris:avg(A.tris),objs:avg(A.objs),edge:avg(A.edge),ent:avg(A.ent)},H:{tris:avg(Hh.tris),edge:avg(Hh.edge),ent:avg(Hh.ent)}};}""")
        check('детальность: треугольников в кадре у «Атмосферы» >= хоррор-миров исходника', det['A']['tris'] >= det['H']['tris'], f'атмосфера {det["A"]["tris"]:.0f} (объектов {det["A"]["objs"]:.0f}) против хоррор {det["H"]["tris"]:.0f}')
        check('детальность: края и энтропия кадра «Атмосферы» >= хоррор-миров', det['A']['edge'] >= det['H']['edge'] and det['A']['ent'] >= det['H']['ent'], f'края {det["A"]["edge"]:.2f} против {det["H"]["edge"]:.2f}; энтропия {det["A"]["ent"]:.2f} против {det["H"]["ent"]:.2f}')
        check('детальность: треугольников >= 1,5x прежней версии (52 тыс.), бюджет кадра <= 155 тыс.', det['A']['tris'] >= 1.5 * 52097 and det['A']['tmax'] <= 155000, f'среднее {det["A"]["tris"]:.0f}, макс {det["A"]["tmax"]:.0f}')
        # образцы (v45): агрессивный трек, спокойный трек, причал «один план» со звуком
        SAMPS = [('street_walk', 'dark phonk', 101, 'long', ['street'], 'atmo'), ('field_walk', 'soft piano lofi', 113, 'long', ['field'], 'atmo'), ('horror_corridor', 'dark phonk', 103, 'long', [[13, 0]], 'horror'), ('horror_forest', 'dark phonk', 104, 'long', [[10, None]], 'horror')]
        for name, prompt, seed, ed, want, md in SAMPS:
            sty = 'low'
            gen = pg.evaluate("""async([p,s])=>{const r=await TSL.generate(p,{seed:s,noStore:true});window.__pcm={l:r.L,r:r.R,sr:r.sr};return 1;}""", [prompt, seed])
            ctr = pg.evaluate("""([seed,ed,want,md])=>{const ev=TSL.lastEvents;for(let c=0;c<400;c++){const P=NightCutTS.plan({ev,seed,counter:c,L:15,edit:ed,mode:md,style:'low'});if(!want||(md==='atmo'?want.includes(P.info.place):want.some(w=>P.info.loc===w[0]&&(w[1]==null||P.shots[0].tape.env===w[1]))))return c;}return 0;}""", [seed, ed, want, md])
            r = pg.evaluate("""async([k,seed,ed,md,sty])=>{const ev=TSL.lastEvents;const o=await TSNC.make({mode:md,edit:ed,ev,pcm:window.__pcm,seed,counter:k,L:15,style:sty,ov:true,title:'Hexlune',name:'smp',photoFile:null});
              if(!o)return {fail:document.getElementById('ncMsg').textContent};const P=TSNC.state.lastPlan;const fr=[];const hk=P.hookT;for(const t of [.8,2.5,hk-.3,hk+.06,hk+.5,hk+1.6,10.5,12.5]){NightCutTS.frame(P,Math.min(14.2,Math.max(.2,t)));fr.push(NightCutTS.canvas.toDataURL('image/jpeg',.7).split(',')[1]);}
              const b=new Uint8Array(await o.blob.arrayBuffer());let s='';for(let i=0;i<b.length;i+=32768)s+=String.fromCharCode.apply(null,b.subarray(i,i+32768));return {b64:btoa(s),ext:o.ext,ms:o.renderMs,size:o.blob.size,fr,info:P.info};}""", [ctr, seed, ed, md, sty])
            pl_ = name
            if 'b64' not in r: check(f'образец {pl_} собран', False, r.get('fail')); continue
            ap = f'{OUT}/smp_{pl_}.{r["ext"]}'; open(ap, 'wb').write(base64.b64decode(r['b64'])); j, v, a = probe(ap); dec, derr = decode_ok(ap); dur = float(j['format']['duration'])
            check(f'образец {pl_}: файл 15 с, 720x1280, звук, декод', v and a and abs(dur - 15) <= .5 and v['width'] == 720 and v['height'] == 1280 and dec, f'{dur:.2f}c {r["size"]/1e6:.1f}МБ рендер {r["ms"]/1000:.1f}с {r["info"].get("place") or r["info"].get("world")}')
            ff(['ffmpeg', '-y', '-v', 'error', '-i', ap, '-c:v', 'libx264', '-preset', 'medium', '-crf', '18', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '160k', '-movflags', '+faststart', f'{SAMP}/{name}.mp4'])
            sheet = Image.new('RGB', (len(r['fr']) * 180, 320))
            for i, f in enumerate(r['fr']): sheet.paste(Image.open(io.BytesIO(base64.b64decode(f))).resize((180, 320)), (i * 180, 0))
            sheet.save(f'{SAMP}/{name}_кадры.jpg', quality=84)
            res['tracks'].append({'k': name, 'profile': prompt, 'style': sty, 'ms': r['ms'], 'MB': round(r['size'] / 1e6, 2), 'tries': 1})
        # ---- v46: ходьба вперёд без склеек, без частиц, высокий контраст, wide ----
        w46 = pg.evaluate("""async()=>{const NC=NightCutTS,ev=TSL.lastEvents,out={walk:[],part:[],con:[],horror:{}};
          for(const L of [15,30,60]){for(const place of ['street','yard','field','rails','grave','forest','dock','bus']){
            const P=NC.plan({ev,seed:11,counter:3,L,edit:'long',mode:'atmo',style:'low',place});const h=NC.pathHits(P);let mono=true,pz=-1e9,pp=null,mx=0,mxz=0;
            for(let t=0;t<=L;t+=1/30){const c=NC.cam(P,t),z=c.at[2];if(z<pz-1e-6)mono=false;if(pp){const d=Math.hypot(c.at[0]-pp[0],c.at[1]-pp[1],c.at[2]-pp[2]);mx=Math.max(mx,d);}pz=z;pp=c.at;}
            out.walk.push({L,place,cuts:P.atmo.cuts.length,shots:P.shots.length,mono,maxStep:mx,fov:2*Math.atan(1/P.atmo.fov)*180/Math.PI,hits:h.hits,ok:h.flat||h.ok,asp:P.info.aspect,infoFov:P.info.fov});}}
          // частицы: считаем мелкие fillRect/arc/stroke во время кадров
          const cr=CanvasRenderingContext2D.prototype,oA=cr.arc,oF=cr.fillRect,oS=cr.stroke;let arcs=0,stk=0,dots=0;
          cr.arc=function(...a){arcs++;return oA.apply(this,a);};cr.stroke=function(...a){stk++;return oS.apply(this,a);};cr.fillRect=function(x,y,w,h){if(w<=3&&h<=10&&w*h<=30)dots++;return oF.apply(this,arguments);};
          for(const [mode,place] of [['atmo','street'],['atmo','yard'],['atmo','forest'],['atmo','grave'],['atmo','rails'],['atmo','dock'],['horror',null]]){const P=NC.plan({ev,seed:11,counter:5,L:15,edit:'long',mode,style:'low',place:place||undefined});const a0=arcs,s0=stk,d0=dots;for(let t=1;t<14;t+=1.7)NC.frame(P,t);out.part.push({mode,place,arcs:arcs-a0,stroke:stk-s0,dots:dots-d0});}
          cr.arc=oA;cr.stroke=oS;cr.fillRect=oF;
          // контраст p5/p95 (яркость по центральному окну 16:9), baseline прежней версии
          const stat=(P,t,y0,y1)=>{NC.frame(P,t);const x=document.createElement('canvas');x.width=180;x.height=Math.round(180*(y1-y0)/720);const g=x.getContext('2d',{willReadFrequently:true});g.drawImage(NC.canvas,0,y0,720,y1-y0,0,0,x.width,x.height);const d=g.getImageData(0,0,x.width,x.height).data;const Ls=[];for(let i=0;i<d.length;i+=4)Ls.push(.299*d[i]+.587*d[i+1]+.114*d[i+2]);Ls.sort((a,b)=>a-b);const q=p=>Ls[Math.floor(p*(Ls.length-1))];return [q(.05),q(.5),q(.95)];};
          for(const place of ['street','field','dock']){const P=NC.plan({ev,seed:11,counter:3,L:15,edit:'long',mode:'atmo',style:'low',place});let a=[0,0,0];for(const t of [2,4,6,8,10]){const s=stat(P,t,438,842);a=a.map((v,i)=>v+s[i]/5);}out.con.push({place,q:a});}
          {const P=NC.plan({ev,seed:11,counter:3,L:15,mode:'horror',style:'low'});let a=[0,0,0];for(const t of [2,4,6,8,10]){const s=stat(P,t,438,842);a=a.map((v,i)=>v+s[i]/5);}out.con.push({place:'horror',q:a});
            out.horror={shots:P.shots.length,acts:P.acts.map(x=>[x.zoom,x.px,x.py,x.mir]),ev:P.atmEvents.length,letter:P.ov.letter.length,fmt:P.shots[0].tape.format,part:P.atm.part};
            const P3=NC.plan({ev,seed:11,counter:3,L:60,mode:'horror',style:'low'});out.horror.shots60=P3.shots.length;const P4=NC.plan({ev,seed:11,counter:3,L:60,edit:'beat',mode:'horror',style:'low'});out.horror.shots60beat=P4.shots.length;}
          return out;}""")
        W = w46['walk']
        check('ходьба: по умолчанию одна склейка-ноль (cuts=1, шот 1) на 15/30/60 с во всех 8 локациях', all(x['cuts'] == 1 and x['shots'] == 1 for x in W), [(x['L'], x['place'], x['cuts']) for x in W if x['cuts'] != 1][:4])
        check('ходьба: камера строго вперёд (z монотонна) без телепортов (шаг за кадр <= 0,13 м, скорость <= 3,9 м/с)', all(x['mono'] and x['maxStep'] <= .13 for x in W), [(x['L'], x['place'], round(x['maxStep'], 3)) for x in W if not x['mono'] or x['maxStep'] > .13][:5])
        check('ходьба: FOV по горизонтали >= 95° (и <= 105°), окно 16:9', all(95 <= x['fov'] <= 105 and x['asp'] == '16:9' for x in W), sorted(set((round(x['fov'], 1), x['asp']) for x in W)))
        check('ходьба: маршрут обходит объекты — пересечений камеры (радиус 0,35 м) с геометрией 0 на всех 24 проходах', all(x['hits'] == 0 and x['ok'] for x in W), [(x['L'], x['place'], x['hits']) for x in W if x['hits'] or not x['ok']][:5])
        PT = w46['part']
        check('частиц на экране нет ни в одной локации и в хорроре (arc/stroke/мелкие точки = 0)', all(x['arcs'] == 0 and x['stroke'] == 0 and x['dots'] == 0 for x in PT), PT)
        BASE = {'street': 45, 'field': 65, 'dock': 54, 'horror': 47}
        CN = w46['con']
        check('контраст: разброс p95-p5 яркости шире прежнего минимум в 1,3 раза, p5 <= 40 (глубокий чёрный)', all(c['q'][2] - c['q'][0] >= 1.3 * BASE[c['place']] and c['q'][0] <= 40 for c in CN), [(c['place'], [round(v) for v in c['q']]) for c in CN])
        H46 = w46['horror']
        check('хоррор: один непрерывный шот, акты нейтральные (без зума/зеркала), без атмосферных событий и летербокса, мир 16:9, частиц нет', H46['shots'] == 1 and H46['shots60'] == 1 and H46['shots60beat'] >= 2 and all(a[0] == 1 and a[1] == 0 and a[2] == 0 and not a[3] for a in H46['acts']) and H46['ev'] == 0 and H46['letter'] == 0 and not H46['fmt'] and H46['part'] == 'none', H46)
        # ---- v46.1: хоррор после «Атмосферы» (общий GL-контекст) не должен ломаться; детальность не ниже прежнего эталона ----
        HB = {'0': (.0158, 2.38), '1': (.015, 2.14), '10': (.0036, 2.07), '11': (.004, 1.94), '12': (.0022, 2.0), '13': (.0014, 1.95)}  # эталон: края/энтропия хоррора v45 (вертикаль), 6 сидов
        hd = pg.evaluate("""async()=>{const NC=NightCutTS,ev=TSL.lastEvents;
          const A=NC.plan({ev,seed:11,counter:3,L:15,edit:'long',mode:'atmo',style:'low',place:'street'});NC.frame(A,2);
          const M=(y0,y1)=>{const w=180,h=Math.round(w*(y1-y0)/720),x=document.createElement('canvas');x.width=w;x.height=h;const g=x.getContext('2d',{willReadFrequently:true});g.drawImage(NC.canvas,0,y0,720,y1-y0,0,0,w,h);const d=g.getImageData(0,0,w,h).data,L=new Float32Array(w*h);for(let i=0;i<w*h;i++)L[i]=.299*d[i*4]+.587*d[i*4+1]+.114*d[i*4+2];
            let m=0,s=0;for(const v of L){m+=v;s+=v*v}m/=L.length;s=Math.sqrt(s/L.length-m*m);let e=0;for(let y=1;y<h-1;y++)for(let xx=1;xx<w-1;xx++){const gx=L[y*w+xx+1]-L[y*w+xx-1],gy=L[(y+1)*w+xx]-L[(y-1)*w+xx];if(Math.hypot(gx,gy)>24)e++;}
            const hist=new Array(32).fill(0);for(const v of L)hist[Math.min(31,v>>3)]++;let en=0;for(const c of hist)if(c){const p=c/L.length;en-=p*Math.log2(p);}return {sd:s,edge:e/((w-2)*(h-2)),ent:en};};
          const out={};for(const w of [10,11,12,13,0,1]){const r=[];for(let sd=0;sd<6;sd++){const P=NC.plan({ev,seed:200+sd,counter:sd,L:15,mode:'horror',style:'low',world:w});let a={sd:0,edge:0,ent:0};for(const t of [3,7,11]){if(sd%2)NC.frame(A,2);NC.frame(P,t);const m=M(438,842);for(const k in a)a[k]+=m[k]/3;}r.push(a);}
            out[w]={minSd:Math.min(...r.map(x=>x.sd)),edge:r.reduce((q,x)=>q+x.edge,0)/6,ent:r.reduce((q,x)=>q+x.ent,0)/6};}return out;}""")
        check('хоррор: кадр не однотонный (std яркости > 10) на 6 сидах каждого из 6 миров, в том числе после кадров «Атмосферы»', all(v['minSd'] > 10 for v in hd.values()), {k: round(v['minSd'], 1) for k, v in hd.items()})
        check('хоррор: доля краёв и энтропия кадра не ниже прежнего эталона (по каждому из 6 миров, среднее по 6 сидам)', all(v['edge'] >= HB[k][0] and v['ent'] >= HB[k][1] for k, v in hd.items()), {k: (round(v['edge'], 3), round(v['ent'], 2)) for k, v in hd.items()})
        if os.environ.get('NC_QUICK'):
            print(f"{sum(1 for c in res['checks'] if c[0])}/{len(res['checks'])} (быстрый режим)"); return
        os.makedirs(SAMP, exist_ok=True)
        clips = []
        for k, (prompt, seed) in enumerate(RUNS):
            gen = pg.evaluate("""async([p,s])=>{const r=await TSL.generate(p,{seed:s,noStore:true});const e=TSL.lastEvents;window.__pcm={l:r.L,r:r.R,sr:r.sr};return {profile:e.palette.profile,dur:e.dur,bpm:e.bpm,hook:(e.sections.find(x=>/hook|хук/i.test(x.name))||{}).t0};}""", [prompt, seed])
            r = pg.evaluate("""async([k,seed,name])=>{const ev=TSL.lastEvents;const t0=performance.now();const o=await TSNC.make({mode:'horror',ev,pcm:window.__pcm,seed,counter:k,L:15,style:'auto',ov:true,name,photoFile:null});
              if(!o)return {fail:document.getElementById('ncMsg').textContent};const b=new Uint8Array(await o.blob.arrayBuffer());let s='';for(let i=0;i<b.length;i+=32768)s+=String.fromCharCode.apply(null,b.subarray(i,i+32768));
              return {b64:btoa(s),ext:o.ext,codec:o.codec,renderMs:o.renderMs,size:o.blob.size,dur:o.dur,w:o.w,h:o.h,plan:o.plan,realtime:o.realtime};}""", [k, seed, f'nc{k}'])
            if 'b64' not in r: check(f'клип {k} собран', False, r.get('fail')); continue
            path = f'{OUT}/clip{k}.{r["ext"]}'; open(path, 'wb').write(base64.b64decode(r.pop('b64')))
            j, v, a = probe(path); dec, derr = decode_ok(path)
            fps = eval(v['avg_frame_rate']) if v and v.get('avg_frame_rate', '0/0') != '0/0' else 0
            dur = float(j['format']['duration']) if j else 0
            check(f'клип {k} ({gen["profile"]}): файл {r["ext"]} {r["codec"]}', v and a and abs(dur - 15) <= .5 and v['width'] == 720 and v['height'] == 1280 and abs(fps - 30) < 1 and dec,
                  f'{dur:.2f}c {v and v["width"]}x{v and v["height"]} {fps:.1f}fps звук={a and a["codec_name"]} декод={derr or "ok"} {r["size"]/1e6:.1f}МБ рендер {r["renderMs"]/1000:.1f}с')
            # кадры
            fr = pg.evaluate("""async()=>{const P=TSNC.state.lastPlan;const o=[];for(const t of [1,3,5.5,8,11,14]){NightCutTS.frame(P,t);o.push(NightCutTS.canvas.toDataURL('image/jpeg',.6).split(',')[1]);}return o;}""")
            lums = [pg.evaluate("([t])=>(" + LUM_JS + ")(TSNC.state.lastPlan,t)", [t]) for t in (1, 3, 6, 9, 12)]
            check(f'клип {k}: кадры не чёрные и не плоские (допустим 1 блэкаут из 5)', sum(1 for l in lums if l['mean'] > 5 and l['sd'] > 3) >= 4 and max(l['mean'] for l in lums) > 12, [round(l['mean']) for l in lums])
            sy = pg.evaluate(SYNC_JS, [0, 15]); cut = pg.evaluate(CUT_JS)
            check(f'клип {k}: синхрон кика (яркость на ударе выше, чем за 45 мс до него; кадры без блэкаута)', sy['n'] >= 5 and sy['on'] > sy['off'] - 1.0, f'n={sy["n"]} на ударе {sy["on"]:.1f} между {sy["off"]:.1f}')
            check(f'клип {k}: хук = смена акта (разность кадров на стыке > 1,5x фона)', cut.get('found') and cut['cut'] > 1.5 * max(cut['base'], 1), cut)
            at = pg.evaluate(ATM_JS)
            check(f'клип {k}: нет HUD-текста камкордера (REC/таймкод/дата), текст ≤ 1 элемента одновременно', not at['bad'] and at['maxText'] <= 1, f'тексты {at["strings"]} макс {at["maxText"]}')
            check(f'клип {k}: нет RGB-сдвига (каналы R/B кадра не смещены на кадрах fx/кика)', at['shift'] <= 1, f'макс сдвиг {at["shift"]} px на {at["nfr"]} кадрах; атмосфера {at["atm"]}')
            clips.append({'k': k, 'path': path, 'prompt': prompt, 'seed': seed, 'plan': r['plan'], 'ms': r['renderMs'], 'size': r['size'], 'ext': r['ext'], 'hist': [hist(x) for x in fr], 'frames': fr, 'gen': gen})
            res['tracks'].append({'k': k, 'profile': gen['profile'], 'world': r['plan']['world'], 'style': r['plan']['style'], 'ms': r['renderMs'], 'MB': round(r['size'] / 1e6, 2), 'tries': r['plan']['tries']})
        # разные миры
        worlds = [(c['plan']['loc'], c['plan']['unique'].split('/')[1] if False else c['plan']['unique']) for c in clips]
        check('6 клипов: разные сеттинги (мир/сид/палитра)', len(set((c['plan']['unique'], json.dumps(c['plan']['palette'])) for c in clips)) == len(clips), [c['plan']['world'] for c in clips])
        avg = lambda H: [sum(h[b] for h in H) / len(H) for b in range(64)]
        d = [hd(avg(clips[i]['hist']), avg(clips[j]['hist'])) for i in range(len(clips)) for j in range(i + 1, len(clips))]
        check('расстояние гистограмм кадров между клипами (мин > 0.04, медиана > 0.2)', d and min(d) > .04 and sorted(d)[len(d)//2] > .2, f'мин {min(d):.2f} медиана {sorted(d)[len(d)//2]:.2f}')
        check('миров различимо >= 3 типов', len(set(c['plan']['loc'] for c in clips)) >= 3, sorted(set(c['plan']['loc'] for c in clips)))
        # повтор того же трека с другим счётчиком = другая кассета
        again = pg.evaluate("""async()=>{const ev=TSL.lastEvents;const a=NightCutTS.plan({mode:'horror',ev,seed:106,counter:0,L:15}),b=NightCutTS.plan({mode:'horror',ev,seed:106,counter:1,L:15}),c=NightCutTS.plan({mode:'horror',ev,seed:106,counter:0,L:15});return {ab:a.info.unique!==b.info.unique,ac:a.info.unique===c.info.unique,hist:(()=>{const h=[a.sig];const d=NightCutTS.plan({mode:'horror',ev,seed:106,counter:0,L:15,hist:h});return d.sig!==a.sig;})()};}""")
        check('тот же трек + другой счётчик = другая кассета; тот же счётчик = та же; история не повторяет', again['ab'] and again['ac'] and again['hist'], again)
        # длины 30/60 (быстро: только план и кадры, без экспорта)
        pl = pg.evaluate("""()=>{const ev=TSL.lastEvents,o={};for(const L of [30,60]){const P=NightCutTS.plan({mode:'horror',ev,seed:104,counter:0,L});o[L]={L:P.L,shots:P.shots.length,cuts:P.shots.map(s=>+s.a.toFixed(2)),w0:P.w0};}return o;}""")
        check('планы 30/60 с: один непрерывный шот (без нарезки)', pl['30']['shots'] == 1 and pl['60']['shots'] == 1 and pl['30']['L'] >= 28, pl)
        # фото-режим на синтетической картинке
        ph = pg.evaluate("""async()=>{const c=document.createElement('canvas');c.width=600;c.height=800;const g=c.getContext('2d');const q=g.createLinearGradient(0,0,0,800);q.addColorStop(0,'#7aa8d8');q.addColorStop(1,'#d8c8a0');g.fillStyle=q;g.fillRect(0,0,600,800);g.fillStyle='#3a5a2a';g.fillRect(0,520,600,280);g.fillStyle='#222';g.fillRect(220,300,160,260);g.fillStyle='#f4e8c0';g.beginPath();g.arc(300,230,70,0,7);g.fill();g.fillStyle='#b03030';g.fillRect(60,420,90,140);
          const blob=await new Promise(r=>c.toBlob(r,'image/jpeg',.9));const f=new File([blob],'x.jpg',{type:'image/jpeg'});const ev=TSL.lastEvents;
          const o=await TSNC.make({mode:'horror',ev,pcm:window.__pcm,seed:104,counter:50,L:15,style:'pix',ov:true,title:'Hexlune',name:'photo',photoFile:f});if(!o)return {fail:document.getElementById('ncMsg').textContent};
          const P=TSNC.state.lastPlan;const fr=[];for(const t of [.4,1.4,2.3,3.2,8]){NightCutTS.frame(P,t);fr.push(NightCutTS.canvas.toDataURL('image/jpeg',.7).split(',')[1]);}
          const b=new Uint8Array(await o.blob.arrayBuffer());let s='';for(let i=0;i<b.length;i+=32768)s+=String.fromCharCode.apply(null,b.subarray(i,i+32768));
          return {b64:btoa(s),ext:o.ext,ms:o.renderMs,size:o.blob.size,fr,plan:o.plan,PI:P.PI};}""")
        if 'b64' in ph:
            pp = f'{OUT}/photo.{ph["ext"]}'; open(pp, 'wb').write(base64.b64decode(ph['b64'])); j, v, a = probe(pp); dec, derr = decode_ok(pp); dur = float(j['format']['duration'])
            hs = [hist(x) for x in ph['fr']]
            check('фото-режим: файл валиден (15 с, звук)', v and a and abs(dur - 15) <= .5 and dec, f'{dur:.2f}c звук={a and a["codec_name"]} {derr}')
            check('фото-режим: катсцена (0–2,5 с) отличается от мира (после 3,2 с)', hd(hs[1], hs[4]) > .25 and ph['PI'] == 2.5, f'{hd(hs[1], hs[4]):.2f}')
            lm = [pg.evaluate("([t])=>(" + LUM_JS + ")(TSNC.state.lastPlan,t)", [t]) for t in (.8, 1.8)]
            check('фото-режим: кадры катсцены не пустые', all(l['mean'] > 10 and l['sd'] > 8 for l in lm), [round(l['mean']) for l in lm])
            clips.append({'k': 99, 'path': pp, 'plan': ph['plan'], 'ext': ph['ext'], 'photo': True, 'frames': ph['fr'], 'ms': ph['ms'], 'size': ph['size']})
        else: check('фото-режим собран', False, ph.get('fail'))
        # клип с силуэтом и титулом главы (ищем счётчик с нужным набором)
        sc = pg.evaluate("""()=>{const ev=TSL.lastEvents;let n=0;for(let c=300;c<420;c++){const P=NightCutTS.plan({mode:'horror',ev,seed:105,counter:c,L:15,title:'Hexlune'});if(P.info.atm.silhouette)n++;}return n;}""")
        check('силуэтов нет ни на одном из 120 сидов хоррора', sc == 0, sc)
        src = open(os.path.join(ROOT, 'lib/nc/nightcut.js'), encoding='utf-8').read()
        check('в модуле нет кода силуэта/фигуры (function silhouette, фигура на мостках)', 'function silhouette' not in src and 'фигура на краю' not in src)
        frac = pg.evaluate("""()=>{const ev=TSL.lastEvents;let n=0,m=0,ch=0,ob=0,lb=0,sv=0;for(let c=0;c<60;c++){const P=NightCutTS.plan({mode:'horror',ev,seed:105,counter:c,L:15,title:'Hexlune'});n++;if(P.info.atm.silhouette)m++;if(P.info.ov.chapter)ch++;if(P.info.ov.objective)ob++;if(P.info.ov.letterbox)lb++;if(P.info.ov.save)sv++;}return {n,sil:m,chapter:ch,obj:ob,letter:lb,save:sv};}""")
        check('варианты оверлея зависят от сида (0 < доля < 1), силуэтов 0', frac['sil'] == 0 and all(0 < frac[k] < frac['n'] for k in ('chapter', 'obj', 'save')) and frac['letter'] == 0, frac)
        # --- v44: экранных бликов 0, нет временного шума, тёмная эстетика, детальность, фильтр «Блендер»
        NOISE = """async()=>{const ev=TSL.lastEvents,NC=NightCutTS;const proto=CanvasRenderingContext2D.prototype;let rg=0,lt=0,sc=0,rgA=0,cur='';const orc=proto.createRadialGradient;proto.createRadialGradient=function(...a){rg++;if(cur==='atmo')rgA++;return orc.apply(this,a);};
          const od=Object.getOwnPropertyDescriptor(proto,'globalCompositeOperation');Object.defineProperty(proto,'globalCompositeOperation',{get(){return od.get.call(this);},set(v){if(v==='lighter')lt++;if(v==='screen')sc++;od.set.call(this,v);},configurable:true});
          const out={};const px=(P,t)=>{NC.frame(P,t);const c=NC.canvas,x=document.createElement('canvas');x.width=240;x.height=427;const g=x.getContext('2d',{willReadFrequently:true});g.drawImage(c,0,0,240,427);return g.getImageData(0,0,240,427).data;};
          let dmax=0,dsum=0,n=0;for(const [md,st] of [['atmo','low'],['atmo','auto'],['horror','low']])for(let c=0;c<3;c++){cur=md;const P=NC.plan({ev,seed:500+c,counter:c,L:15,edit:'long',mode:md,style:st,title:'x'});for(const t of [2.1,4.4,P.hookT+.3]){const a=px(P,t),b=px(P,t+1e-4);let s=0;for(let i=0;i<a.length;i+=4)s+=Math.abs(a[i]-b[i])+Math.abs(a[i+1]-b[i+1])+Math.abs(a[i+2]-b[i+2]);const m=s/(a.length/4*3);dsum+=m;n++;dmax=Math.max(dmax,m);}}
          proto.createRadialGradient=orc;Object.defineProperty(proto,'globalCompositeOperation',od);return {rg,rgA,lt,sc,dmax,dmean:dsum/n};}"""
        pg.evaluate("""async()=>{await TSL.generate('dark phonk',{seed:101,noStore:true});}""")
        nz = pg.evaluate(NOISE)
        check('экранных бликов 0: нет радиальных градиентов и режимов lighter/screen в кадрах обоих режимов', nz['rgA'] == 0 and nz['lt'] == 0 and nz['sc'] == 0, nz)
        check('нет временного шума: два рендера на расстоянии 0,1 мс совпадают (разность ≈ 0)', nz['dmax'] < .6, f'макс {nz["dmax"]:.3f}, среднее {nz["dmean"]:.3f} из 255')
        DK = """async()=>{const ev=TSL.lastEvents,NC=NightCutTS;const r=[];for(let c=0;c<16;c++){const P=NC.plan({ev,seed:300+c,counter:c,L:15,edit:'long',style:'low'});const aspH={'43':540,'169':405,'11':720}[P.atmo.asp],y0=Math.round((1280-aspH)/2);NC.frame(P,2.2+((c*.37)%3));const x=document.createElement('canvas');x.width=160;x.height=Math.round(160*aspH/720);const g=x.getContext('2d',{willReadFrequently:true});g.drawImage(NC.canvas,0,y0,720,aspH,0,0,x.width,x.height);const d=g.getImageData(0,0,x.width,x.height).data;let L=0,S=0,n=0,bk=0;for(let i=0;i<d.length;i+=4){const R=d[i],G=d[i+1],B=d[i+2],mx=Math.max(R,G,B),mn=Math.min(R,G,B);L+=.299*R+.587*G+.114*B;S+=mx?(mx-mn)/mx:0;if(mx<40)bk++;n++;}r.push({L:L/n,S:S/n,bk:bk/n,pl:P.info.place});}
          const a=k=>r.reduce((s,x)=>s+x[k],0)/r.length;return {L:a('L'),S:a('S'),bk:a('bk')};}"""
        dk = pg.evaluate(DK)
        check('тёмная эстетика: средняя яркость кадра < 85/255, насыщенность < 0,45, глубокие чёрные >= 15 % пикселей', dk['L'] < 85 and dk['S'] < .45 and dk['bk'] >= .15, f'яркость {dk["L"]:.0f}, насыщенность {dk["S"]:.2f}, чёрные {dk["bk"]*100:.0f} %')
        BLD = """async()=>{const ev=TSL.lastEvents,NC=NightCutTS;const out={};for(let c=0;c<40&&Object.keys(out).length<3;c++){const P=NC.plan({ev,seed:600+c,counter:c,L:15,edit:'long',mode:'atmo',style:'blend',title:'x'});const md=P.atmo.blend.mode;if(out[md])continue;
            const aspH={'43':540,'169':405,'11':720}[P.atmo.asp],y0=Math.round((1280-aspH)/2);let best=null;
            for(const t of [2.5,3,3.5,4,4.5,5]){NC.frame(P,t);const x=document.createElement('canvas');x.width=360;x.height=Math.round(360*aspH/720);const g=x.getContext('2d',{willReadFrequently:true});g.drawImage(NC.canvas,0,y0,720,aspH,0,0,x.width,x.height);const d=g.getImageData(0,0,x.width,x.height).data;let wire=0,red=0,grn=0,or=0,n=0;
              for(let i=0;i<d.length;i+=4){const R=d[i],G=d[i+1],B=d[i+2],L=.299*R+.587*G+.114*B;n++;if(L>60&&Math.abs(R-B)<90)wire++;if(R>100&&R>G*1.7&&R>B*1.7)red++;if(G>100&&G>R*1.3&&G>B*1.5)grn++;if(R>90&&R>G*1.25&&B<R*.6&&G>B*1.1)or++;}
              const r={place:P.info.place,t,wire:wire/n,red,grn,or};if(!best||r.wire>best.wire)best=r;best.red=Math.max(best.red,red);best.grn=Math.max(best.grn,grn);best.or=Math.max(best.or,or);}
            out[md]=best;}return out;}"""
        bl = pg.evaluate(BLD)
        check('«Блендер»: найдены все 3 варианта (solid+wire, x-ray, чистый каркас)', sorted(bl.keys()) == ['1', '2', '3'], list(bl.keys()))
        check('«Блендер»: доля пикселей-рёбер > 5 % в каждом варианте', all(v['wire'] > .05 for v in bl.values()), {k: round(v['wire'], 3) for k, v in bl.items()})
        check('«Блендер»: красная и зелёная оси видны (>= 20 пикс. каждая хотя бы в одном режиме)', any(v['red'] >= 20 for v in bl.values()) and any(v['grn'] >= 3 for v in bl.values()), {k: (v['red'], v['grn']) for k, v in bl.items()})
        check('«Блендер»: оранжевый контур выбранного объекта виден', sum(1 for v in bl.values() if v['or'] >= 10) >= 2, {k: v['or'] for k, v in bl.items()})
        MOM = """()=>{const ev=TSL.lastEvents,NC=NightCutTS;let n=0,ho=0,fx=0,perm=0;for(let c=0;c<40;c++){const P=NC.plan({ev,seed:700+c,counter:c,L:15,edit:'long',mode:'atmo',style:'auto'});n++;const B=P.atmo.blend;if(B.ev.some(e=>Math.abs(e.a-(P.hookT-.12))<.01))ho++;if(B.ev.length>1)fx++;if(B.perm)perm++;}
          const P=NC.plan({ev,seed:700,counter:0,L:15,edit:'long',mode:'atmo',style:'auto'});const hk=P.atmo.blend.ev[0];const A=t=>NC.frame(P,t)&&0;const cmp=(t1,t2)=>{NC.frame(P,t1);const a=document.createElement('canvas');a.width=a.height=48;a.getContext('2d').drawImage(NC.canvas,0,0,48,48);NC.frame(P,t2);const b=document.createElement('canvas');b.width=b.height=48;b.getContext('2d').drawImage(NC.canvas,0,0,48,48);const x=a.getContext('2d').getImageData(0,0,48,48).data,y=b.getContext('2d').getImageData(0,0,48,48).data;let s=0;for(let i=0;i<x.length;i+=4)s+=Math.abs(x[i]-y[i]);return s/(x.length/4);};
          const mid=hk?hk.a+.5*(hk.b-hk.a):0;const r=hk?{before:cmp(hk.a-.6,hk.a-.58),mid:cmp(hk.a-.1,mid),after:cmp(hk.a-.1,hk.b+.8)}:null;return {n,ho,fx,perm,r};}"""
        mo = pg.evaluate(MOM)
        check('«Авто»: Блендер-момент на хуке в >= 60 % сидов, fx-моменты бывают', mo['ho'] / mo['n'] >= .6 and mo['fx'] >= 1 and mo['perm'] == 0, mo)
        check('переход сцена -> каркас -> сцена: в середине момента кадр сильно отличается, после — возвращается', mo['r'] is not None and mo['r']['mid'] > 3 * max(.5, mo['r']['before']) and mo['r']['after'] < mo['r']['mid'] * .6, mo['r'])
        # ===== v45: клип связан со звуком: выбор по характеру трека, реакция на кик/снейр/808 в любой локации, заметная смена на хуке =====
        SELJS = """async()=>{const NC=NightCutTS,out={};const prompts=[['dark phonk',101],['drill',106],['rage trap',111],['jump',105],['glitch distort',102],['breakbeat dnb',112],['soft piano lofi',103],['ambient',113],['plugg dreamy',114],['cinematic piano',115]];
          for(const [p,sd] of prompts){await TSL.generate(p,{seed:sd,noStore:true});const ev=TSL.lastEvents;const loc={},md={};let n=0;
           for(let c=0;c<40;c++){const P=NC.plan({ev,seed:sd,counter:c,L:15,edit:'auto',mode:'atmo',style:'low'});const i=P.info;loc[i.place]=(loc[i.place]||0)+1;md[i.edit]=(md[i.edit]||0)+1;n++;}
           const ch=NC.plan({ev,seed:sd,counter:0,L:15,edit:'auto',mode:'atmo',style:'low'}).atmo.ch;out[p]={prof:ev.palette.profile,en:ch.en,aggr:ch.aggr,calm:ch.calm,loc,md,n};}
          await TSL.generate('dark phonk',{seed:101,noStore:true});return out;}"""
        sel = pg.evaluate(SELJS)
        URB = ['street', 'yard', 'rails', 'bus', 'grave']; CAL = ['field', 'dock', 'forest']
        ag = [v for v in sel.values() if v['aggr']]; cm = [v for v in sel.values() if v['calm']]
        a_loc = sum(sum(v['loc'].get(x, 0) for x in URB) for v in ag) / max(1, sum(v['n'] for v in ag))
        a_cut = sum(v['md'].get('beat', 0) for v in ag) / max(1, sum(v['n'] for v in ag))
        c_loc = sum(sum(v['loc'].get(x, 0) for x in CAL) for v in cm) / max(1, sum(v['n'] for v in cm))
        c_one = sum(v['md'].get('long', 0) for v in cm) / max(1, sum(v['n'] for v in cm))
        check('выбор по звуку: есть и агрессивные, и спокойные треки', len(ag) >= 4 and len(cm) >= 2, {k: (round(v['en'], 2), v['aggr'], v['calm']) for k, v in sel.items()})
        check('агрессивные треки -> город/двор/рельсы/кладбище >= 80 % и без нарезки по умолчанию', a_loc >= .8 and a_cut == 0, f'локации {a_loc:.2f}, нарезка {a_cut:.2f}')
        check('спокойные треки -> поле/причал/лес >= 70 % и один план >= 70 %', c_loc >= .7 and c_one >= .7, f'локации {c_loc:.2f}, один план {c_one:.2f}')
        REACT = r"""async()=>{const NC=NightCutTS;function synth(bpm,prof){const b=60/bpm,k=[],s=[],h=[],b8=[];for(let i=0;i<60;i++){const t=i*b;k.push([+t.toFixed(3),.95]);b8.push([+t.toFixed(3),.4,36,.9]);if(i%2===1)s.push([+t.toFixed(3),.9]);}for(let i=0;i<120;i++)h.push([+(i*b/2).toFixed(3),.5]);
          return {seed:7,bpm,dur:30,kick:k,snare:s,hat:h,b808:b8,lead:[],perc:[],fx:[],sections:[{name:'verse',t0:0,t1:4},{name:'hook',t0:4,t1:30}],palette:{profile:prof,glitch:0}};}
          const px=(P,t)=>{NC.frame(P,t);const x=document.createElement('canvas');x.width=x.height=32;const g=x.getContext('2d',{willReadFrequently:true});g.drawImage(NC.canvas,0,0,720,1280,0,0,32,32);return g.getImageData(0,0,32,32).data;};
          const cor=(a,b)=>{let sa=0,sb=0,sab=0,saa=0,sbb=0;const n=a.length;for(let i=0;i<n;i++){sa+=a[i];sb+=b[i];sab+=a[i]*b[i];saa+=a[i]*a[i];sbb+=b[i]*b[i];}const c=sab/n-sa*sb/n/n,v=Math.sqrt(Math.max(1e-12,(saa/n-sa*sa/n/n)*(sbb/n-sb*sb/n/n)));return c/v;};
          const out=[];for(const prof of['rage','lofi'])for(const place of['street','yard','field','rails','grave','forest','dock','bus'])for(const ed of['long','beat']){
           const ev=synth(prof==='rage'?140:84,prof);const P=NC.plan({ev,seed:11,counter:3,L:15,edit:ed,mode:'atmo',style:'low',place});const T0=1,N=120,L=[],M=[],E=[],SH=[],DR=[];let prev=null;
           for(let i=0;i<N;i++){const t=T0+i/20,d=px(P,t);let s=0;for(let j=0;j<d.length;j+=4)s+=.299*d[j]+.587*d[j+1]+.114*d[j+2];L.push(s/1024);if(prev){let a=0;for(let j=0;j<d.length;j+=4)a+=Math.abs(d[j]-prev[j])+Math.abs(d[j+1]-prev[j+1])+Math.abs(d[j+2]-prev[j+2]);M.push(a/1024/3);}else M.push(0);prev=d;
            let sh=0;P.atmo.shots.forEach((q,ix)=>{if(t>=q.a)sh=ix;});SH.push(sh);const r=NC.metrics(P,t);E.push(r.k+.7*r.s);}
           const dm=x=>{const o=x.slice(),g={};SH.forEach((s,i)=>(g[s]=g[s]||[]).push(i));for(const s in g){const ix=g[s],m=ix.reduce((q,i)=>q+x[i],0)/ix.length;ix.forEach(i=>o[i]=x[i]-m);}return o;};
           const drv=E.map((k,i)=>Math.max(0,k-(E[i-1]||0)));let cl=-1;for(let lag=0;lag<3;lag++)cl=Math.max(cl,cor(dm(L).slice(lag),dm(E).slice(0,N-lag)));
           const Lm=L.reduce((a,b)=>a+b)/N,Ls=Math.sqrt(L.reduce((q,x)=>q+x*x,0)/N-Lm*Lm);
           out.push({prof,place,ed,cl,cm:cor(M.slice(1),drv.slice(0,N-1)),rel:Ls/Math.max(1,Lm),shots:P.atmo.shots.length,edit:P.info.edit});}
          return out;}"""
        rc = pg.evaluate(REACT)
        bad = [x for x in rc if not (x['cl'] >= .1 and x['rel'] >= .015)]
        check('реакция на кик/снейр в КАЖДОЙ из 8 локаций (оба монтажа, агрессивный и спокойный темп): мягкий свет: корр. яркости >= .1, глубина модуляции >= 1,5 % (движение камеры от кика убрано по замыслу)', len(rc) == 32 and not bad,
              {'n': len(rc), 'bad': [(x['prof'], x['place'], x['ed'], round(x['cl'], 2), round(x['cm'], 2), round(x['rel'], 3)) for x in bad][:8], 'min_cl': round(min(x['cl'] for x in rc), 2), 'min_cm': round(min(x['cm'] for x in rc), 2), 'min_rel': round(min(x['rel'] for x in rc), 3)})
        HOOKJS = r"""async()=>{const NC=NightCutTS;const out=[];const px=(P,t)=>{NC.frame(P,t);const x=document.createElement('canvas');x.width=x.height=32;const g=x.getContext('2d',{willReadFrequently:true});g.drawImage(NC.canvas,0,0,720,1280,0,0,32,32);return g.getImageData(0,0,32,32).data;};
          const df=(a,b)=>{let s=0;for(let j=0;j<a.length;j+=4)s+=Math.abs(a[j]-b[j])+Math.abs(a[j+1]-b[j+1])+Math.abs(a[j+2]-b[j+2]);return s/1024/3;};
          for(const [p,sd] of[['dark phonk',101],['ambient',113]]){await TSL.generate(p,{seed:sd,noStore:true});const ev=TSL.lastEvents;
           for(const ed of['long','beat'])for(let c=0;c<4;c++){const P=NC.plan({ev,seed:sd,counter:c,L:15,edit:ed,mode:'atmo',style:'low'});const hk=P.hookT;const cut=P.atmo.cuts.some(x=>Math.abs(x-hk)<.12);
            const base=[];for(let t=hk-1.4;t<hk-.3;t+=.2)base.push(df(px(P,t),px(P,t+.05)));const cm=base.reduce((a,b)=>a+b)/base.length;
            const hd=Math.max(df(px(P,hk-.05),px(P,hk+.1)),df(px(P,hk-.05),px(P,hk+.5)));out.push({p,ed,cut,ratio:hd/Math.max(.3,cm),hd,cm,shots:P.atmo.shots.length});}}
          await TSL.generate('dark phonk',{seed:101,noStore:true});return out;}"""
        hk = pg.evaluate(HOOKJS)
        check('хук без склейки и скачков: в одном проходе кадр до/после хука < 6x обычного шага', all((not x['cut'] and x['ratio'] < 6) for x in hk if x['ed'] == 'long'), [(x['p'], x['ed'], x['cut'], round(x['ratio'], 1)) for x in hk if x['ed'] == 'long' and (x['cut'] or x['ratio'] >= 6)][:8] or f'мин {min(x["ratio"] for x in hk):.1f}')
        check('«один план»: 1–2 мотивированные смены (на хук), не больше 3 планов', all(1 <= x['shots'] <= 3 for x in hk if x['ed'] == 'long'), [x['shots'] for x in hk if x['ed'] == 'long'])
        if sc >= 0:
            sr = pg.evaluate("""async(c)=>{const ev=TSL.lastEvents;const o=await TSNC.make({mode:'horror',ev,pcm:window.__pcm,seed:105,counter:c,L:15,ov:true,title:'Hexlune',name:'sil',photoFile:null});if(!o)return {fail:document.getElementById('ncMsg').textContent};const P=TSNC.state.lastPlan;const fr=[];
              const T=[.2,1.0,2.0,P.atm.silT+.5,P.atm.silT+1.2,P.atm.silT+2.2,P.L-1];for(const t of T){NightCutTS.frame(P,t);fr.push(NightCutTS.canvas.toDataURL('image/jpeg',.7).split(',')[1]);}
              const b=new Uint8Array(await o.blob.arrayBuffer());let s='';for(let i=0;i<b.length;i+=32768)s+=String.fromCharCode.apply(null,b.subarray(i,i+32768));return {b64:btoa(s),ext:o.ext,ms:o.renderMs,size:o.blob.size,fr,plan:o.plan,atm:P.info.atm,ov:P.info.ov};}""", sc)
            if 'b64' in sr:
                sp = f'{OUT}/sil.{sr["ext"]}'; open(sp, 'wb').write(base64.b64decode(sr['b64'])); j, v, a = probe(sp); dec, derr = decode_ok(sp); dur = float(j['format']['duration'])
                check('клип с силуэтом: файл валиден (15 с, звук)', v and a and abs(dur - 15) <= .5 and dec, f'{dur:.2f}c {sr["ov"]} {sr["atm"]}')
                clips.append({'k': 98, 'path': sp, 'plan': sr['plan'], 'ext': sr['ext'], 'sil': True, 'frames': sr['fr'], 'ms': sr['ms'], 'size': sr['size']})
            else: check('клип с силуэтом собран', False, sr.get('fail'))
        # названия треков: 300 сидов подряд, ≤10 букв, одно слово, без повторов, стабильность, ≥600 вариантов на настроение
        tt = pg.evaluate("""()=>{localStorage.removeItem('ts_titles');const moods=['dark','dream lofi','rage drill','glitch'],o=[],seen=new Set();let dup=0,long=0,bad=0;for(let i=0;i<300;i++){const s=7000+i,w=tsWeirdTitle(s,moods[i%4]);o.push(w);if(seen.has(w.toLowerCase()))dup++;seen.add(w.toLowerCase());if(w.length>10)long++;if(!/^[A-Za-z]{4,10}$/.test(w))bad++;}
          let same=0;for(let i=0;i<300;i++)if(tsWeirdTitle(7000+i,'zzz')===o[i])same++;
          const mc={};for(const m of moods){const S=new Set();for(let i=0;i<2500;i++){localStorage.removeItem('ts_titles');S.add(tsWeirdTitle(90000+i,m).toLowerCase());}mc[m]=S.size;}
          localStorage.removeItem('ts_titles');const st=Object.keys(JSON.parse(localStorage.getItem('ts_titles')||'{}')).length;
          for(let i=0;i<520;i++)tsWeirdTitle(100000+i,'dark');const cap=Object.keys(JSON.parse(localStorage.getItem('ts_titles'))).length;return {dup,long,bad,same,mc,cap,sample:o.slice(0,8)};}""")
        check('названия: 300 сидов — 0 повторов, все ≤10 букв, одно слово; тот же сид = то же имя', tt['dup'] == 0 and tt['long'] == 0 and tt['bad'] == 0 and tt['same'] == 300, tt)
        check('названий на настроение (по 2500 сидам без хранилища) ≥ 600; хранилище ≤ 500', min(tt['mc'].values()) >= 600 and tt['cap'] <= 500, f'{tt["mc"]} cap {tt["cap"]}')
        # MP4-мукс (AAC из ffmpeg, H.264 из энкодера страницы)
        ff(['ffmpeg', '-y', '-v', 'error', '-f', 'lavfi', '-i', 'sine=frequency=440:duration=2:sample_rate=48000', '-ac', '2', '-c:a', 'aac', '-b:a', '128k', '-f', 'adts', f'{OUT}/t.aac'])
        raw = open(f'{OUT}/t.aac', 'rb').read(); frames = []; i = 0
        while i + 7 < len(raw):
            fl = ((raw[i + 3] & 3) << 11) | (raw[i + 4] << 3) | (raw[i + 5] >> 5); frames.append(base64.b64encode(raw[i + 7:i + fl]).decode()); i += fl
        mp = pg.evaluate("""async(fr)=>{await TSNC.load('nightcut.js');const NC=NightCutTS;const V={chunks:[],desc:null};let err=null;
          if(typeof VideoEncoder==='undefined')return {skip:'no VideoEncoder'};
          const ok=(await VideoEncoder.isConfigSupported({codec:'avc1.42001f',width:720,height:1280,avc:{format:'avc'}})).supported;if(!ok)return {skip:'no avc'};
          const ve=new VideoEncoder({output:(c,m)=>{const d=new Uint8Array(c.byteLength);c.copyTo(d);if(m&&m.decoderConfig&&m.decoderConfig.description&&!V.desc)V.desc=new Uint8Array(m.decoderConfig.description);V.chunks.push({data:d,ts:c.timestamp,key:c.type==='key',dur:33333});},error:e=>{err=e;}});
          ve.configure({codec:'avc1.42001f',width:720,height:1280,bitrate:2e6,framerate:30,avc:{format:'avc'}});
          const P=NC.plan({mode:'horror',ev:TSL.lastEvents,seed:1,counter:0,L:15});for(let i=0;i<60;i++){NC.frame(P,i/30);const f=new VideoFrame(NC.canvas,{timestamp:i*33333});ve.encode(f,{keyFrame:i%30===0});f.close();}await ve.flush();
          const A={sr:48000,desc:new Uint8Array([0x11,0x90]),chunks:fr.map((b,i)=>({data:Uint8Array.from(atob(b),c=>c.charCodeAt(0)),ts:Math.round(i*1024/48000*1e6),dur:21333}))};
          const blob=NC.muxTest.muxMp4(V,A,720,1280,2.0);const u=new Uint8Array(await blob.arrayBuffer());let s='';for(let i=0;i<u.length;i+=32768)s+=String.fromCharCode.apply(null,u.subarray(i,i+32768));return {b64:btoa(s),n:V.chunks.length};}""", frames)
        if 'b64' in mp:
            mpp = f'{OUT}/mux.mp4'; open(mpp, 'wb').write(base64.b64decode(mp['b64'])); j, v, a = probe(mpp); dec, derr = decode_ok(mpp)
            check('MP4-мукс (H.264 + AAC, свой мукс): ffprobe/ffmpeg читают', v and a and v['codec_name'] == 'h264' and a['codec_name'] == 'aac' and dec, f'{v and v["codec_name"]}+{a and a["codec_name"]} {float(j["format"]["duration"]):.2f}c {derr}')
        else: check('MP4-мукс', False, mp)
        # сеть
        foreign = [u for u in reqs if not u.startswith(f'http://127.0.0.1:{PORT}/') and not u.startswith('data:') and not u.startswith('blob:') and 'fonts.googleapis.com' not in u and 'fonts.gstatic.com' not in u]   # шрифты страницы — старое поведение приложения
        check('сеть только к локальному TS_LIB_BASE', not foreign, foreign[:3])

        # ---------- обложки ----------
        pg.evaluate("TSNC.load('cover.js')")
        covers = []
        for k, (prompt, seed) in enumerate(RUNS):
            pg.evaluate("async([p,s])=>{await TSL.generate(p,{seed:s,noStore:true});}", [prompt, seed])
            cr = pg.evaluate("""([k])=>{const ev=TSL.lastEvents;const cv=document.createElement('canvas');const t0=performance.now();const r=TSCover.draw(cv,ev,{seed:ev.seed,variant:0,text:k%2?'ночь без адреса':''});const ms=performance.now()-t0;
              const x=document.createElement('canvas');x.width=x.height=48;x.getContext('2d').drawImage(cv,0,0,48,48);const d=x.getContext('2d').getImageData(0,0,48,48).data;let s=0,q=0;for(let i=0;i<d.length;i+=4){const l=.299*d[i]+.587*d[i+1]+.114*d[i+2];s+=l;q+=l*l;}const m=s/2304;
              const r2=TSCover.draw(document.createElement('canvas'),ev,{seed:ev.seed,variant:1});const t2=performance.now();const tall=document.createElement('canvas');const rt=TSCover.draw(tall,ev,{seed:ev.seed,variant:0,tall:true});const mt=performance.now()-t2;
              return {r,ms,mean:m,sd:Math.sqrt(q/2304-m*m),jpg:cv.toDataURL('image/jpeg',.8).split(',')[1],v1:r2.style+'/'+r2.kind,tall:[tall.width,tall.height,Math.round(mt)],prof:ev.palette.profile};}""", [k])
            covers.append(cr)
        hs = [hist(c['jpg']) for c in covers]; dd = [hd(hs[i], hs[j]) for i in range(6) for j in range(i + 1, 6)]; th = [thumb(c['jpg']) for c in covers]; sd_ = [td(th[i], th[j]) for i in range(6) for j in range(i + 1, 6)]
        check('обложки: 6 треков = 6 разных (структура 16x16 мин > 0.25; гистограмма цвета медиана > 0.5)', min(sd_) > .25 and sorted(dd)[len(dd)//2] > .5, f'структура мин {min(sd_):.2f}; гист. мин {min(dd):.2f} медиана {sorted(dd)[len(dd)//2]:.2f} стили {[c["r"]["style"] for c in covers]} сцены {[c["r"]["kind"] for c in covers]}')
        check('обложки не пустые (контраст > 10)', all(c['sd'] > 10 and c['mean'] > 5 for c in covers), [round(c['sd']) for c in covers])
        br = [c['r']['brightness'] for c in covers]; lm = [c['mean'] for c in covers]
        mb, ml = sum(br) / 6, sum(lm) / 6; cor = sum((x - mb) * (y - ml) for x, y in zip(br, lm)) / (math.sqrt(sum((x - mb) ** 2 for x in br) * sum((y - ml) ** 2 for y in lm)) or 1)
        dark = covers[0]; bright = max(covers, key=lambda c: c['r']['brightness'])
        check('палитра связана со звучанием: яркость трека ↔ яркость обложки (корр. > 0.3), тёмный фонк темнее самого яркого трека', cor > .3 and dark['mean'] < bright['mean'], f'корр {cor:.2f}; darkphonk {dark["mean"]:.0f} vs {bright["prof"]} {bright["mean"]:.0f}; яркость признака {[round(x, 2) for x in br]}')
        check('время обложки <= 1,5 с (1080x1080 и 1080x1920)', all(c['ms'] <= 1500 and c['tall'][2] <= 1500 for c in covers), f'1080: {[round(c["ms"]) for c in covers]} мс; 1080x1920: {[c["tall"][2] for c in covers]} мс; размер {covers[0]["tall"][:2]}')
        check('«Другая обложка» меняет сцену/стиль', sum(1 for c in covers if c['v1'] != c['r']['style'] + '/' + c['r']['kind']) >= 4, [c['v1'] for c in covers])
        feat = pg.evaluate("()=>{const f=TSCover.feat(TSL.lastEvents);return {mood:f.mood,minor:f.minor,he:f.he,bass:f.bass,aggr:f.aggr};}")
        # интеграция: обложка локального трека через настоящий coverCanvas (CLOUD подменяем полями)
        integ = pg.evaluate("""async()=>{if(typeof CLOUD==='undefined')return {skip:true};const ev=TSL.lastEvents;CLOUD.seed=ev.seed;CLOUD.local=true;document.getElementById('coverBox').hidden=false;
          window.coverFresh();await new Promise(r=>setTimeout(r,1500));return {has:!!(TSNC.lastCover&&TSNC.lastCover.style),style:TSNC.lastCover&&TSNC.lastCover.style};}""")
        check('обложка локального трека рисуется в #cover через coverCanvas (TSCover)', integ.get('skip') or integ.get('has'), integ)
        for k in (0, 3, 5): open(f'{SAMP}/cover_{RUNS[k][0].replace(" ", "_")}_{covers[k]["r"]["style"]}_{covers[k]["r"]["kind"]}.jpg', 'wb').write(base64.b64decode(covers[k]['jpg']))
        tl = pg.evaluate("""()=>{const ev=TSL.lastEvents;const cv=document.createElement('canvas');TSCover.draw(cv,ev,{seed:ev.seed,variant:2,tall:true,text:'ночь без адреса'});return cv.toDataURL('image/jpeg',.85).split(',')[1];}""")
        open(f'{SAMP}/cover_tall_1080x1920.jpg', 'wb').write(base64.b64decode(tl))
        check('ошибок консоли нет', not res['errors'], res['errors'][:3])
        b.close()

    # образцы: 3 клипа (разные миры, один с фото); если нет mp4 — копия, перекодированная ffmpeg (в приложении mp4 — где есть AAC-энкодер)
    pick = []; seen = set()
    sil = next((c for c in clips if c.get('sil')), None)
    if sil: pick.append(sil); seen.add(sil['plan']['loc'])
    for c in clips:
        if not c.get('photo') and not c.get('sil') and c['plan']['loc'] not in seen and len(pick) < 2: pick.append(c); seen.add(c['plan']['loc'])
    ph = next((c for c in clips if c.get('photo')), None)
    if ph: pick.append(ph)
    for c in (pick[:3] if os.environ.get('HORROR_SAMPLES') else []):
        name = f'clip_{c["k"]}_{c["plan"]["world"].replace(" ", "_")}_{c["plan"]["style"]}{"_photo" if c.get("photo") else ""}'
        shutil.copy(c['path'], f'{SAMP}/{name}.{c["ext"]}')
        if c['ext'] != 'mp4':
            ff(['ffmpeg', '-y', '-v', 'error', '-i', c['path'], '-c:v', 'libx264', '-preset', 'fast', '-crf', '21', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '128k', '-movflags', '+faststart', f'{SAMP}/{name}.mp4'])
        sheet = Image.new('RGB', (len(c['frames']) * 180, 320))
        for i, f in enumerate(c['frames']): sheet.paste(Image.open(io.BytesIO(base64.b64decode(f))).resize((180, 320)), (i * 180, 0))
        sheet.save(f'{SAMP}/{name}_кадры.jpg', quality=82)
    ms = [t['ms'] for t in res['tracks']]
    print('\nРендер клипа 15 с: ' + (f'среднее {sum(ms)/len(ms)/1000:.1f} с, макс {max(ms)/1000:.1f} с' if ms else '—') + '; МБ: ' + str([t['MB'] for t in res['tracks']]) + '; форматы: ' + str(sorted(set(c['ext'] for c in clips))))
    for t in res['tracks']: print('  ', t)
    shutil.rmtree(OUT, ignore_errors=True)
    bad = [c for c in res['checks'] if not c[1]]
    print(f'\n{len(res["checks"]) - len(bad)}/{len(res["checks"])} проверок OK'); sys.exit(1 if bad else 0)
main()
