#!/usr/bin/env python3
"""v37 CLEAN_SYN: без явных слов в подсказке нет эмбиент-слоёв / сигнатур / шумового «воздуха» / постели / колокольчиков / реверс-хвоста и фриза;
явные слова (rain, ambient, vinyl, bell, ...) их возвращают. Сравнение до/после (generate(..., {cleanSyn:false}) = прежнее поведение): LUFS, клипы, хук > остального, слои, время сборки.
Запуск: python3 tools/test_clean.py [папка_вывода] [seeds=101,202,303]   (playwright, numpy, soundfile, ffmpeg; Chrome — /usr/bin/google-chrome или $CHROME)"""
import sys, os, json, base64, re, subprocess, threading, http.server, functools
import numpy as np, soundfile as sf
from playwright.sync_api import sync_playwright
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app')
OUT = sys.argv[1] if len(sys.argv) > 1 else '/tmp/out_clean'; os.makedirs(OUT, exist_ok=True)
SEEDS = [int(x) for x in (sys.argv[2] if len(sys.argv) > 2 else '101,202,303').split(',')]
NEUTRAL = ['', 'dark trap', 'soft lofi chill', 'dreamy hyperpop', 'phonk dark 808', 'glitch distort', 'jump']
EXPL = [('rain', 'rain', lambda i: 'rain' in i['syn']['amb']), ('дождь Токио', 'дождь', lambda i: 'rain' in i['syn']['amb']), ('ветер wind', 'wind', lambda i: 'wind' in i['syn']['amb']),
        ('vinyl', 'vinyl', lambda i: 'vinyl' in i['syn']['amb']), ('ambient', 'ambient', lambda i: i['syn']['amb'] == ['ambient'] and i['instReq']['amb']),
        ('dark trap bell', 'bell', lambda i: i['syn']['bell']), ('soft glass', 'glass', lambda i: i['syn']['bell']), ('trap noise', 'noise', lambda i: i['syn']['air'])]
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a, **k): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=ROOT)); threading.Thread(target=srv.serve_forever, daemon=True).start()
url = f'http://127.0.0.1:{srv.server_port}/index.html'; LIBURL = f'http://127.0.0.1:{srv.server_port}/lib/'
JS = """async([pr,seed,clean])=>{const r=await TSL.generate(pr,{seed,noStore:true,cleanSyn:clean});const b=TSL.wavBlob(r.L,r.R),u=new Uint8Array(await b.arrayBuffer());let s='';for(let i=0;i<u.length;i+=32768)s+=String.fromCharCode.apply(null,u.subarray(i,i+32768));
 return{info:{syn:r.info.syn,ear:r.info.ear,secs:r.info.secs,ms:r.info.ms,nLayers:r.info.nLayers,instReq:{amb:r.info.instReq.amb},nBuf:r.info.nBuf},b64:btoa(s)}}"""
def ff_loud(path):
    t = subprocess.run(['ffmpeg', '-nostats', '-i', path, '-af', 'ebur128=peak=true', '-f', 'null', '-'], capture_output=True, text=True).stderr
    return float(re.findall(r'I:\s+(-?[\d.]+) LUFS', t)[-1]), float(re.findall(r'Peak:\s+(-?[\d.]+) dBFS', t)[-1])
def meas(path, inf):
    x, sr = sf.read(path); I, tp = ff_loud(path); secs = []
    for s_ in inf['secs']:
        sf.write(f'{OUT}/_seg.wav', x[int(s_['t0'] * sr):int(s_['t1'] * sr)], sr); secs.append((s_['name'], ff_loud(f'{OUT}/_seg.wav')[0]))
    hk = [l for n, l in secs if n == 'hook']; lo = [l for n, l in secs if n in ('intro', 'verse', 'break', 'outro')]
    return dict(I=I, tp=tp, clip=int((np.abs(x) >= .999).sum()), hook_gt=bool(hk and lo and np.mean(hk) > np.mean(lo)), ms=inf['ms'], nl=inf.get('nLayers') or 0, dur=len(x) / sr, nbuf=inf.get('nBuf', 0))
bad = []; rows = {'neutral': {True: [], False: []}}
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox'])
    ctx = b.new_context(); ctx.add_init_script(f"window.TS_LIB_BASE='{LIBURL}'"); pg = ctx.new_page(); pg.on('pageerror', lambda e: print('PAGE ERROR', str(e)[:200])); pg.goto(url); pg.wait_for_function('!!window.TSL', timeout=30000)
    pg.evaluate(JS, ['', 1, True])   # прогрев
    for pr in NEUTRAL:
        for sd in SEEDS:
            for clean in (False, True):
                r = pg.evaluate(JS, [pr, sd, clean]); nm = f'{(pr or "free").replace(" ", "-")}_{sd}_{"clean" if clean else "old"}'; path = f'{OUT}/{nm}.wav'; open(path, 'wb').write(base64.b64decode(r['b64'])); i = r['info']; m = meas(path, i); rows['neutral'][clean].append(m)
                if clean:
                    s_ = i['syn']; ear = i['ear'] or {}
                    ok = (not s_['amb']) and s_['sig'] == 0 and s_['bed'] is None and not s_['bell'] and not s_['air'] and s_['xfx'] == 0 and (not ear or ear.get('sig') == 'off')
                    if not ok: bad.append(f'{nm}: syn={s_} ear.sig={ear.get("sig")}')
                    if m['clip'] or not m['hook_gt']: bad.append(f'{nm}: clip={m["clip"]} hook>rest={m["hook_gt"]}')
                else:
                    s_ = i['syn']
                    if not s_['amb'] and s_['sig'] == 0 and s_['bed'] is None and not s_['bell'] and not s_['air'] and s_['xfx'] == 0: rows.setdefault('old_quiet', []).append(nm)
    for pr, word, chk in EXPL:
        for sd in SEEDS[:2]:
            r = pg.evaluate(JS, [pr, sd, True]); nm = f'x_{word}_{sd}'; path = f'{OUT}/{nm}.wav'; open(path, 'wb').write(base64.b64decode(r['b64'])); i = r['info']; m = meas(path, i)
            if not chk(i): bad.append(f'{nm}: слово не вернуло слой: syn={i["syn"]}')
            if m['clip'] or not m['hook_gt'] or not (-14.5 <= m['I'] <= -8): bad.append(f'{nm}: clip={m["clip"]} hook>rest={m["hook_gt"]} LUFS={m["I"]}')
            print(f'  явное «{word}» s{sd}: amb={i["syn"]["amb"]} bell={i["syn"]["bell"]} air={i["syn"]["air"]} bed={i["syn"]["bed"]} LUFS {m["I"]:.1f} клипов {m["clip"]} хук>{m["hook_gt"]}')
    b.close()
def agg(L, k): return float(np.mean([m[k] for m in L]))
print('до/после (нейтральные подсказки, %d треков):' % len(rows['neutral'][True]))
for lab, c in (('до (cleanSyn:false)', False), ('после (CLEAN_SYN)', True)):
    L = rows['neutral'][c]; print(f'  {lab:20s} LUFS {agg(L,"I"):.2f} (мин {min(m["I"] for m in L):.1f}, макс {max(m["I"] for m in L):.1f}), ист.пик макс {max(m["tp"] for m in L):.1f}, клипов {sum(m["clip"] for m in L)}, хук>остального {sum(m["hook_gt"] for m in L)}/{len(L)}, слоёв {agg(L,"nl"):.1f}, сборка {agg(L,"ms")/1000:.2f} с (макс {max(m["ms"] for m in L)/1000:.1f}), сэмплов {agg(L,"nbuf"):.1f}')
print(f'  «до» без amb/sig/bed/bell/air вообще: {len(rows.get("old_quiet", []))} из {len(rows["neutral"][False])}')
dt = agg(rows['neutral'][True], 'ms') - agg(rows['neutral'][False], 'ms'); print(f'  сборка после − до: {dt/1000:+.2f} с'); 
if dt > 1000: bad.append(f'сборка медленнее на {dt/1000:.2f} с (> 1 с)')
print('FAIL:' if bad else 'OK', *bad, sep='\n  ' if bad else ' ')
sys.exit(1 if bad else 0)
