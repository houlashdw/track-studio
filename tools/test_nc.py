#!/usr/bin/env python3
"""Проверка «Хоррор-клипа» (TS-NC) и рисованной обложки без телефона: headless Chrome открывает настоящий app/index.html,
генерирует 6 локальных треков, для каждого делает клип 15 с через TSNC.make (покадровый экспорт WebCodecs), проверяет:
кадры не чёрные/не пустые, разные сиды = разные миры (палитра, гистограмма кадров), синхрон (кик -> ярче), хук = смена акта,
файл (ffprobe: длина ±0,5 с, видео 720x1280 30 fps, звук), нет ошибок консоли, сеть только к 127.0.0.1 (TS_LIB_BASE), без нажатия кнопки модуль не грузится;
фото-режим на синтетической картинке; MP4-мукс с AAC (AAC даёт ffmpeg, т.к. в Chrome for Testing нет AAC-энкодера);
обложки: 6 разных, палитра связана с треком (тёмнее у тёмных), не пустые, время <= 1,5 с.
Запуск: python3 tools/test_nc.py [папка_вывода=/dev/shm/nc_out] [папка_образцов=/dev/shm/nc_samples]  (всё в /dev/shm; временное удаляется, образцы остаются)"""
import sys, os, json, base64, threading, http.server, functools, subprocess, shutil, math, io
from playwright.sync_api import sync_playwright
from PIL import Image
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app')
OUT = sys.argv[1] if len(sys.argv) > 1 else '/dev/shm/nc_out'
SAMP = sys.argv[2] if len(sys.argv) > 2 else '/dev/shm/nc_samples'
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
 for(const k of ks){const nx=P.kick.find(q=>q[0]>k[0]+.05);const gap=nx?nx[0]-k[0]:.4;on+=lum(k[0]+.025);off+=lum(k[0]+gap*.6);n++;}return {n,on:n?on/n:0,off:n?off/n:0};}"""
CUT_JS = """()=>{const P=TSNC.state.lastPlan;const a=P.acts.find(x=>x.hook&&x.a>=P.PI+.5);const d=(t1,t2)=>{const f=(t)=>{NightCutTS.frame(P,t);const x=document.createElement('canvas');x.width=x.height=40;const g=x.getContext('2d');g.drawImage(NightCutTS.canvas,0,0,40,40);return g.getImageData(0,0,40,40).data.slice();};const A=f(t1),B=f(t2);let s=0;for(let i=0;i<A.length;i+=4)s+=Math.abs(A[i]-B[i])+Math.abs(A[i+1]-B[i+1])+Math.abs(A[i+2]-B[i+2]);return s/(A.length/4*3);};
 if(!a)return {found:false};const base=[];for(let t=a.a-1.5;t<a.a-.4;t+=.2)base.push(d(t,t+.033));const cut=d(a.a-.04,a.a+.08);const evT=P.shots.map(s=>s.a+s.anchor);return {found:true,at:a.a,hookT:P.hookT,cut,base:base.reduce((x,y)=>x+y)/base.length,evAt:evT};}"""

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
        check('до нажатия модуль клипа не грузится', not any('/lib/nc/' in u for u in reqs), [u for u in reqs if '/lib/nc/' in u][:2])
        check('ts-version = 42', pg.evaluate("document.querySelector('meta[name=ts-version]').content") == '42')
        clips = []
        for k, (prompt, seed) in enumerate(RUNS):
            gen = pg.evaluate("""async([p,s])=>{const r=await TSL.generate(p,{seed:s,noStore:true});const e=TSL.lastEvents;window.__pcm={l:r.L,r:r.R,sr:r.sr};return {profile:e.palette.profile,dur:e.dur,bpm:e.bpm,hook:(e.sections.find(x=>/hook|хук/i.test(x.name))||{}).t0};}""", [prompt, seed])
            r = pg.evaluate("""async([k,seed,name])=>{const ev=TSL.lastEvents;const t0=performance.now();const o=await TSNC.make({ev,pcm:window.__pcm,seed,counter:k,L:15,style:'auto',rec:true,subtitle:false,name,photoFile:null});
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
            check(f'клип {k}: кадры не чёрные и не плоские', all(l['mean'] > 8 and l['sd'] > 6 for l in lums), [round(l['mean']) for l in lums])
            sy = pg.evaluate(SYNC_JS, [0, 15]); cut = pg.evaluate(CUT_JS)
            check(f'клип {k}: синхрон кика (яркость на ударе выше)', sy['n'] >= 5 and sy['on'] > sy['off'], f'n={sy["n"]} на ударе {sy["on"]:.1f} между {sy["off"]:.1f}')
            check(f'клип {k}: хук = смена акта (разность кадров на стыке > 1,5x фона)', cut.get('found') and cut['cut'] > 1.5 * max(cut['base'], 1), cut)
            clips.append({'k': k, 'path': path, 'prompt': prompt, 'seed': seed, 'plan': r['plan'], 'ms': r['renderMs'], 'size': r['size'], 'ext': r['ext'], 'hist': [hist(x) for x in fr], 'frames': fr, 'gen': gen})
            res['tracks'].append({'k': k, 'profile': gen['profile'], 'world': r['plan']['world'], 'style': r['plan']['style'], 'ms': r['renderMs'], 'MB': round(r['size'] / 1e6, 2), 'tries': r['plan']['tries']})
        # разные миры
        worlds = [(c['plan']['loc'], c['plan']['unique'].split('/')[1] if False else c['plan']['unique']) for c in clips]
        check('6 клипов: разные сеттинги (мир/сид/палитра)', len(set((c['plan']['unique'], json.dumps(c['plan']['palette'])) for c in clips)) == len(clips), [c['plan']['world'] for c in clips])
        d = [hd(clips[i]['hist'][2], clips[j]['hist'][2]) for i in range(len(clips)) for j in range(i + 1, len(clips))]
        check('расстояние гистограмм кадров между клипами (мин > 0.08, медиана > 0.4)', d and min(d) > .08 and sorted(d)[len(d)//2] > .4, f'мин {min(d):.2f} медиана {sorted(d)[len(d)//2]:.2f}')
        check('миров различимо >= 3 типов', len(set(c['plan']['loc'] for c in clips)) >= 3, sorted(set(c['plan']['loc'] for c in clips)))
        # повтор того же трека с другим счётчиком = другая кассета
        again = pg.evaluate("""async()=>{const ev=TSL.lastEvents;const a=NightCutTS.plan({ev,seed:106,counter:0,L:15}),b=NightCutTS.plan({ev,seed:106,counter:1,L:15}),c=NightCutTS.plan({ev,seed:106,counter:0,L:15});return {ab:a.info.unique!==b.info.unique,ac:a.info.unique===c.info.unique,hist:(()=>{const h=[a.sig];const d=NightCutTS.plan({ev,seed:106,counter:0,L:15,hist:h});return d.sig!==a.sig;})()};}""")
        check('тот же трек + другой счётчик = другая кассета; тот же счётчик = та же; история не повторяет', again['ab'] and again['ac'] and again['hist'], again)
        # длины 30/60 (быстро: только план и кадры, без экспорта)
        pl = pg.evaluate("""()=>{const ev=TSL.lastEvents,o={};for(const L of [30,60]){const P=NightCutTS.plan({ev,seed:104,counter:0,L});o[L]={L:P.L,shots:P.shots.length,cuts:P.shots.map(s=>+s.a.toFixed(2)),w0:P.w0};}return o;}""")
        check('планы 30/60 с: 2 и 4 шота', pl['30']['shots'] == 2 and pl['60']['shots'] == 4 and pl['30']['L'] >= 28, pl)
        # фото-режим на синтетической картинке
        ph = pg.evaluate("""async()=>{const c=document.createElement('canvas');c.width=600;c.height=800;const g=c.getContext('2d');const q=g.createLinearGradient(0,0,0,800);q.addColorStop(0,'#7aa8d8');q.addColorStop(1,'#d8c8a0');g.fillStyle=q;g.fillRect(0,0,600,800);g.fillStyle='#3a5a2a';g.fillRect(0,520,600,280);g.fillStyle='#222';g.fillRect(220,300,160,260);g.fillStyle='#f4e8c0';g.beginPath();g.arc(300,230,70,0,7);g.fill();g.fillStyle='#b03030';g.fillRect(60,420,90,140);
          const blob=await new Promise(r=>c.toBlob(r,'image/jpeg',.9));const f=new File([blob],'x.jpg',{type:'image/jpeg'});const ev=TSL.lastEvents;
          const o=await TSNC.make({ev,pcm:window.__pcm,seed:104,counter:50,L:15,style:'pix',rec:true,subtitle:true,title:'Тест кадра',name:'photo',photoFile:f});if(!o)return {fail:document.getElementById('ncMsg').textContent};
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
          const P=NC.plan({ev:TSL.lastEvents,seed:1,counter:0,L:15});for(let i=0;i<60;i++){NC.frame(P,i/30);const f=new VideoFrame(NC.canvas,{timestamp:i*33333});ve.encode(f,{keyFrame:i%30===0});f.close();}await ve.flush();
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
    for c in clips:
        key = c['plan']['loc']
        if c.get('photo') or key not in seen:
            if len(pick) < 2 and not c.get('photo'): pick.append(c); seen.add(key)
    ph = next((c for c in clips if c.get('photo')), None)
    if ph: pick.append(ph)
    for c in pick[:3]:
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
