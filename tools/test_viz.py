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


# ---- режим «merc» (python3 tools/test_viz.py OUT SHEET merc): сцена «Ртуть» + HUD + 2D-запас + контактный лист ----
MERC_RUNS = [('dark phonk', 201, 'darkphonk'), ('glitchcore glitch', 202, 'glitchcore'), ('cinematic', 203, 'cinematic'), ('ambient soft', 204, 'ambient')]   # профиль проверяется; для cinematic сид подбирается
MERC_JS = """([t])=>{const c=document.getElementById('vizCv');const d=TSVIZ.drawAt(t);const g=c.getContext('2d').getImageData(0,0,c.width,c.height).data;let s=0,q=0,n=0;
 for(let i=0;i<g.length;i+=16){const l=.299*g[i]+.587*g[i+1]+.114*g[i+2];s+=l;q+=l*l;n++;}const m=s/n;
 return{ms:d,mean:m,sd:Math.sqrt(Math.max(0,q/n-m*m)),png:c.toDataURL('image/png').split(',')[1],kick:TSVIZ.mercState(t).kick,kAge:TSVIZ.mercState(t).kAge};}"""
HUD_JS = """([t])=>{const c=document.getElementById('vizCv'),x=c.getContext('2d');TSVIZ.hud(true);TSVIZ.drawAt(t);const A=x.getImageData(0,0,c.width,c.height).data.slice();
 TSVIZ.hud(false);TSVIZ.drawAt(t);const B=x.getImageData(0,0,c.width,c.height).data;TSVIZ.hud(true);let k=0;for(let i=0;i<A.length;i+=4){if(Math.abs(A[i]-B[i])>8||Math.abs(A[i+1]-B[i+1])>8||Math.abs(A[i+2]-B[i+2])>8)k++;}return k;}"""
TIME_JS = """(t)=>{const c=document.getElementById('vizCv'),x=c.getContext('2d');const a=[];for(let i=0;i<60;i++){const t0=performance.now();TSVIZ.drawAt(t+i/30);x.getImageData(0,0,1,1);a.push(performance.now()-t0);}return a;}"""

def merc_suite():
    import re
    from PIL import Image
    out2 = os.environ.get('MERC_OUT', '/home/claude/out_viz2'); os.makedirs(out2, exist_ok=True)
    res = {'errors': [], 'tracks': []}
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'),
                              args=['--no-sandbox', '--autoplay-policy=no-user-gesture-required', '--use-gl=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'])
        ctx = b.new_context(viewport={'width': 1000, 'height': 900}); ctx.add_init_script(f"window.TS_LIB_BASE='{LIBURL}'"); pg = ctx.new_page()
        pg.on('pageerror', lambda e: res['errors'].append('pageerror: ' + str(e)[:200]))
        IGN = ('ERR_TUNNEL_CONNECTION_FAILED', 'Failed to load resource', 'bad HTTP response code (404)')
        pg.on('console', lambda m: res['errors'].append('console: ' + m.text[:200]) if m.type == 'error' and not any(x in m.text for x in IGN) else None)
        pg.goto(url); pg.wait_for_function('!!window.TSVIZ && !!window.TSL', timeout=30000)
        frames_all = []
        for k, (prompt, seed, want) in enumerate(MERC_RUNS):
            gen = """async([p,s])=>{const r=await TSL.generate(p,{seed:s,noStore:true});return TSL.lastEvents;}"""
            ev = pg.evaluate(gen, [prompt, seed])
            for s2 in range(seed + 100, seed + 160):   # если профиль не совпал с целевым — ищем сид, который его даёт
                if ev['palette']['profile'] == want: break
                ev = pg.evaluate(gen, [prompt, s2]); seed = s2
            pg.evaluate('([e])=>{TSVIZ.setEvents(e,null)}', [ev])
            scene = pg.evaluate('([e])=>TSVIZ.sceneOf(e)', [ev])
            secs = ev['sections']
            hook = next((s for s in secs if re.search(r'hook|хук|chorus|припев', s['name'], re.I)), None)
            verse = next((s for s in secs if re.search(r'verse|куплет|куп', s['name'], re.I)), secs[0] if secs else None)
            snares = [x[0] for x in ev['snare']]
            kicks = [x for x in ev['kick'] if x[0] > 4 and x[1] > .6 and all(abs(x[0] - s) > .25 for s in snares)]
            kt = kicks[len(kicks) // 2][0] if kicks else 4.0
            hm = (hook['t0'] + hook['t1']) / 2 if hook else ev['dur'] * .6
            vm = (verse['t0'] + verse['t1']) / 2 if verse else ev['dur'] * .3
            ts = [4.0, vm, hm, kt + .03, kt + .35, max(1.0, ev['dur'] - 6)]
            fr = [pg.evaluate(MERC_JS, [t]) for t in ts]
            for i, f in enumerate(fr):
                open(f'{out2}/m{k}_{i}.png', 'wb').write(base64.b64decode(f['png'])); frames_all.append(f)
            hud_px = pg.evaluate(HUD_JS, [hm])
            gi = pg.evaluate('()=>TSVIZ.glInfo()')
            res['tracks'].append({'prompt': prompt, 'profile': ev['palette']['profile'], 'scene': scene, 'kicks': len(ev['kick']),
                                  'hook': hook is not None, 'hud_px': hud_px, 'pulse': {'at': fr[3]['kick'], 'gap': fr[4]['kick'], 'lum_at': fr[3]['mean'], 'lum_gap': fr[4]['mean']},
                                  'sd': [round(f['sd'], 1) for f in fr], 'means': [round(f['mean'], 1) for f in fr], 'gl': gi})
            print(prompt, seed, ev['palette']['profile'], scene, 'kick', round(fr[3]['kick'], 2), 'gap', round(fr[4]['kick'], 2), 'hud_px', hud_px, 'sd', res['tracks'][-1]['sd'], flush=True)
        # запасной 2D-путь на первом треке (принудительно)
        pg.evaluate('()=>TSVIZ.force2d(true)')
        f2 = pg.evaluate(MERC_JS, [4.0])
        pg.evaluate('()=>TSVIZ.force2d(false)')
        open(f'{out2}/fallback2d.png', 'wb').write(base64.b64decode(f2['png']))
        res['fallback2d'] = {'sd': round(f2['sd'], 1), 'mean': round(f2['mean'], 1)}
        # время кадра: 60 кадров подряд с чтением пикселей (как выше)
        times = pg.evaluate(TIME_JS, [30.0])
        res['gl_ms_avg'] = sum(times) / len(times); res['gl_ms_max'] = max(times)
        res['glInfo'] = pg.evaluate('()=>TSVIZ.glInfo()')
        b.close()
    fails = []
    for tr in res['tracks']:
        if tr['scene'] != 'merc': fails.append(f"сцена не «Ртуть» для {tr['profile']}: {tr['scene']}")
        if min(tr['sd']) < 5: fails.append(f"пустой кадр {tr['prompt']} sd={tr['sd']}")
        if tr['pulse']['at'] <= tr['pulse']['gap']: fails.append(f"пульс кика {tr['prompt']}: at {tr['pulse']['at']:.2f} <= gap {tr['pulse']['gap']:.2f}")
        if tr['hud_px'] < 500: fails.append(f"HUD не виден {tr['prompt']}: {tr['hud_px']} px")
    if res['fallback2d']['sd'] < 5: fails.append('2D-запас пустой')
    if res['errors']: fails.append(f"ошибки консоли: {res['errors'][:3]}")
    if res['gl_ms_avg'] > 200: fails.append(f"кадр {res['gl_ms_avg']:.1f} мс > 200 (программный GL)")
    res['fails'] = fails
    json.dump(res, open(f'{out2}/result_merc.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('WebGL:', res['glInfo'], 'frame avg %.1f ms max %.1f' % (res['gl_ms_avg'], res['gl_ms_max']), '2D fallback', res['fallback2d'], 'errors', len(res['errors']))
    print('FAIL' if fails else 'OK', fails)
    # контактный лист: 4 трека × 6 кадров (строки — треки), 180x320 каждый
    ims = [Image.open(f'{out2}/m{k}_{i}.png').convert('RGB').resize((180, 320)) for k in range(len(MERC_RUNS)) for i in range(6)]
    sh = Image.new('RGB', (180 * 6, 320 * len(MERC_RUNS)), (20, 20, 20))
    for n, im in enumerate(ims): sh.paste(im, ((n % 6) * 180, (n // 6) * 320))
    sh.save(f'{out2}/sheet.png'); print('sheet', f'{out2}/sheet.png', len(ims), 'frames')
    return 1 if fails else 0

if len(sys.argv) > 3 and sys.argv[3] == 'merc':
    sys.exit(merc_suite())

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
    pg.evaluate('([e])=>TSVIZ.setEvents(e,"fog")', [ev0])   # 2D-сцена (как раньше у dark phonk); «Ртуть» мерится отдельно в режиме merc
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
