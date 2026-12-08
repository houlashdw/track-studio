#!/usr/bin/env python3
"""Проверка визуала (TS-VIZ) без телефона: headless Chromium открывает настоящий app/index.html,
генерирует 6 локальных треков разных профилей, рисует кадры по фиксированным временам.
Запуск: python3 tools/test_viz.py [папка_вывода] [папка_sheet]
Проверяет: кадры не пустые, меняются во времени и между профилями, пиксельная синхронизация с киками
(яркость в момент кика выше, чем между кикам), среднее время кадра 720p, нет ошибок консоли.
Записи видео (MediaRecorder) — только проверка, что браузер умеет писать canvas; сама кнопка тестом не нажимается."""
import sys, os, json, base64, threading, http.server, functools
from playwright.sync_api import sync_playwright
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app')
OUT = sys.argv[1] if len(sys.argv) > 1 else '/tmp/viz_out'
SHEET = sys.argv[2] if len(sys.argv) > 2 else '/home/claude/out_viz'
os.makedirs(OUT, exist_ok=True); os.makedirs(SHEET, exist_ok=True)
RUNS = [('dark phonk', 101), ('glitch distort', 102), ('soft piano lofi', 103), ('bright fast hyperpop', 104), ('jump', 105), ('drill', 106)]

class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a, **k): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=ROOT))
threading.Thread(target=srv.serve_forever, daemon=True).start()
url = f'http://127.0.0.1:{srv.server_port}/index.html'; LIBURL = f'http://127.0.0.1:{srv.server_port}/lib/'

# кадр в момент t: средняя яркость, разброс, PNG (base64); всё в браузере
STATS = """([t])=>{const c=document.getElementById('vizCv');const d=TSVIZ.drawAt(t);c.getContext('2d').getImageData(0,0,1,1);const u=c.toDataURL('image/png');
 const g=c.getContext('2d').getImageData(0,0,c.width,c.height).data;let s=0,q=0,n=0;for(let i=0;i<g.length;i+=16){const l=.299*g[i]+.587*g[i+1]+.114*g[i+2];s+=l;q+=l*l;n++;}
 const m=s/n;return{ms:d,mean:m,sd:Math.sqrt(Math.max(0,q/n-m*m)),png:u.split(',')[1]};}"""
res = {'errors': [], 'tracks': []}
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox', '--autoplay-policy=no-user-gesture-required'])
    ctx = b.new_context(viewport={'width': 1000, 'height': 900}); ctx.add_init_script(f"window.TS_LIB_BASE='{LIBURL}'"); pg = ctx.new_page()
    pg.on('pageerror', lambda e: res['errors'].append('pageerror: ' + str(e)[:200]))
    IGN = ('ERR_TUNNEL_CONNECTION_FAILED', 'Failed to load resource', 'bad HTTP response code (404)')   # внешние шрифты/сеть песочницы, не визуал
    pg.on('console', lambda m: res['errors'].append('console: ' + m.text[:200]) if m.type == 'error' and not any(x in m.text for x in IGN) else None)
    pg.goto(url); pg.wait_for_function('!!window.TSVIZ && !!window.TSL', timeout=30000)
    res['canRecord'] = pg.evaluate('TSVIZ.canRecord()')
    for k, (prompt, seed) in enumerate(RUNS):
        ev = pg.evaluate("""async([p,s])=>{const r=await TSL.generate(p,{seed:s,noStore:true});return TSL.lastEvents;}""", [prompt, seed])
        scene = pg.evaluate('([e])=>{TSVIZ.setEvents(e,null);return TSVIZ.sceneOf(e)}', [ev])
        # кик с сильным ударом без снейра рядом: для проверки вспышки
        snares = [x[0] for x in ev['snare']]
        kicks = [x for x in ev['kick'] if x[0] > 4 and x[1] > .6 and all(abs(x[0] - s) > .25 for s in snares)]
        kt = kicks[len(kicks) // 2][0] if kicks else None
        ts = [4.0, 9.3, 17.7, 26.1, 40.2, 58.8]   # 6 кадров: разные места трека
        frames = [pg.evaluate(STATS, [t]) for t in ts]
        for i, f in enumerate(frames):
            open(f'{OUT}/{k}_{i}.png', 'wb').write(base64.b64decode(f['png']))
        sync = None
        if kt is not None:
            a = pg.evaluate(STATS, [kt + .03])['mean']; bb = pg.evaluate(STATS, [kt + .35])['mean']; c_ = pg.evaluate(STATS, [kt + .5])['mean']
            sync = {'kick_t': kt, 'at_kick': a, 'gap': (bb + c_) / 2, 'delta': a - (bb + c_) / 2}
        res['tracks'].append({'prompt': prompt, 'seed': seed, 'scene': scene, 'profile': ev['palette']['profile'], 'kicks': len(ev['kick']), 'nLead': len(ev['lead']), 'nFx': len(ev['fx']), 'sections': [s['name'] for s in ev['sections']], 'frames': [{k2: f[k2] for k2 in ('ms', 'mean', 'sd')} for f in frames], 'sync': sync})
        print(prompt, scene, 'kicks', len(ev['kick']), 'sync', sync and round(sync['delta'], 2), flush=True)
    # время кадра 720p: 120 кадров подряд на треке 0, с полным чтением пикселей (иначе GPU-очередь не считается)
    ev0 = pg.evaluate("""async()=>{const r=await TSL.generate('dark phonk',{seed:101,noStore:true});return TSL.lastEvents;}""")
    pg.evaluate('([e])=>TSVIZ.setEvents(e,null)', [ev0])
    times = pg.evaluate("""()=>{const a=[],c=document.getElementById('vizCv'),x=c.getContext('2d');for(let i=0;i<120;i++){const t0=performance.now();TSVIZ.drawAt(10+i/30);x.getImageData(0,0,c.width,c.height);a.push(performance.now()-t0);}return a;}""")
    res['ms_avg'] = sum(times) / len(times); res['ms_max'] = max(times)
    b.close()

# проверки
fails = []
for tr in res['tracks']:
    for f in tr['frames']:
        if f['sd'] < 5: fails.append(f"пустой кадр {tr['prompt']} sd={f['sd']:.1f}")
    if tr['sync'] is None or tr['sync']['delta'] <= 0: fails.append(f"синхрон кика {tr['prompt']}: {tr['sync']}")
means = [[f['mean'] for f in tr['frames']] for tr in res['tracks']]
if all(max(m) - min(m) < 1 for m in means): fails.append('кадры не меняются во времени')
scenes = {tr['scene'] for tr in res['tracks']}
if len(scenes) < 3: fails.append(f'мало разных сцен: {scenes}')
if res['errors']: fails.append(f"ошибки: {res['errors'][:3]}")
if res['ms_avg'] > 16: fails.append(f"кадр {res['ms_avg']:.1f} мс > 16 (headless, без GPU)")
res['fails'] = fails
json.dump(res, open(f'{OUT}/result.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
for tr in res['tracks']:
    print(f"{tr['prompt']:<22} {tr['scene']:<8} kicks={tr['kicks']:<4} lead={tr['nLead']:<4} fx={tr['nFx']:<3} sync={tr['sync'] and round(tr['sync']['delta'], 1)} sd={[round(f['sd']) for f in tr['frames']]}")
print('canRecord', res['canRecord'], 'frame avg %.1f ms max %.1f' % (res['ms_avg'], res['ms_max']), 'errors', len(res['errors']))
print('FAIL' if fails else 'OK', fails)
# контактный лист 12 кадров (по 2 с каждого трека)
try:
    from PIL import Image
    ims = [Image.open(f'{OUT}/{k}_{i}.png').convert('RGB').resize((180, 320)) for k in range(6) for i in (0, 3)]
    sh = Image.new('RGB', (180 * 6, 320 * 2), (20, 20, 20))
    for n, im in enumerate(ims): sh.paste(im, ((n // 2) * 180, (n % 2) * 320))
    sh.save(f'{SHEET}/sheet.png'); print('sheet', f'{SHEET}/sheet.png')
except ImportError:
    print('PIL не установлен: контактный лист не собран')
