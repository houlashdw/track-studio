#!/usr/bin/env python3
"""Проверка «Промпт обложки» и «Своя картинка» (TS-NC, app/index.html): headless Chrome + настоящий index.html.
Промпт: <=350 симв., есть «no people», без имён артистов, разные треки = разные промпты, детерминизм, счётчик «Другой промпт», копирование и открытие ссылки (заглушки).
Картинка: синтетический PNG -> обложка 1080x1080 и 1080x1920, палитра сдвинута к треку, ни одного запроса вне 127.0.0.1 и ни одного POST, сброс возвращает рисованную.
Запуск: python3 tools/test_cover_ai.py [out=/dev/shm/cover_ai_out] [samples=/dev/shm/cover_samples]   (всё в /dev/shm)"""
import sys, os, re, io, base64, threading, http.server, functools, shutil
from playwright.sync_api import sync_playwright
from PIL import Image, ImageDraw
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app')
OUT = sys.argv[1] if len(sys.argv) > 1 else '/dev/shm/cover_ai_out'
SAMP = sys.argv[2] if len(sys.argv) > 2 else '/dev/shm/cover_samples'
os.makedirs(OUT, exist_ok=True); os.makedirs(SAMP, exist_ok=True)
RUNS = [('dark phonk', 101), ('soft piano lofi', 103), ('bright fast hyperpop', 104), ('ambient', 113), ('drill', 106)]
BAD = re.compile(r'drake|travis|kanye|playboi|carti|juice|xxx|eminem|nirvana|beatles|pixar|disney|nintendo|sony|blender|midjourney|ghibli|banksy|by [A-Z][a-z]+ [A-Z]', re.I)
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a, **k): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=ROOT)); threading.Thread(target=srv.serve_forever, daemon=True).start()
PORT = srv.server_port; url = f'http://127.0.0.1:{PORT}/index.html'; LIBURL = f'http://127.0.0.1:{PORT}/lib/'
res = []
def check(n, ok, info=''):
    res.append(bool(ok)); print(('OK   ' if ok else 'FAIL ') + n + ('  ' + str(info) if info != '' else ''), flush=True)
# синтетическая картинка: зелёно-оранжевая сцена с яркой деталью справа (умный кроп должен её взять в 9:16)
im = Image.new('RGB', (1600, 900), (40, 150, 60)); d = ImageDraw.Draw(im)
for i in range(0, 1600, 40): d.rectangle([i, 600 + (i % 80), i + 30, 900], fill=(230, 140, 20))
d.ellipse([1150, 150, 1450, 450], fill=(250, 240, 90)); d.rectangle([1250, 450, 1350, 700], fill=(20, 20, 20))
src = f'{OUT}/synth.png'; im.save(src)
def mean(img):
    x = img.convert('RGB').resize((32, 32)); px = list(x.getdata()); n = len(px); return [sum(p[i] for p in px) / n for i in range(3)]
def dist(a, b): return sum((x - y) ** 2 for x, y in zip(a, b)) ** .5
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox'])
    ctx = b.new_context(viewport={'width': 1000, 'height': 900}); ctx.add_init_script(f"window.TS_LIB_BASE='{LIBURL}'"); pg = ctx.new_page()
    errs = []; reqs = []
    IGN = ('ERR_TUNNEL_CONNECTION_FAILED', 'Failed to load resource', 'bad HTTP response code (404)')
    pg.on('pageerror', lambda e: errs.append(str(e)[:200]))
    pg.on('console', lambda m: errs.append(m.text[:200]) if m.type == 'error' and not any(x in m.text for x in IGN) else None)
    pg.on('request', lambda r: reqs.append((r.method, r.url)))
    pg.goto(url); pg.wait_for_function('!!window.TSL && !!window.TSNC', timeout=40000); pg.wait_for_timeout(800)
    check('ts-version >= 49', int(pg.evaluate("document.querySelector('meta[name=ts-version]').content")) >= 49)
    pg.evaluate("window.__opened=null;window.__copied=null;window.open=(u)=>{window.__opened=u;return {}};"
                "navigator.clipboard&&(navigator.clipboard.writeText=async(t)=>{window.__copied=t});")
    pg.evaluate("TSNC.load('cover.js')")
    prompts = {}; det = {}
    for prompt, seed in RUNS:
        pg.evaluate("async([p,s])=>{await TSL.generate(p,{seed:s,noStore:true});const ev=TSL.lastEvents;CLOUD.seed=ev.seed;CLOUD.local=true;document.getElementById('coverBox').hidden=false;window.__cpseed=ev.seed;}", [prompt, seed])
        pg.evaluate("window.__opened=null;window.__copied=null;"); pg.click('#cpBtn'); pg.wait_for_timeout(500)
        t1 = pg.input_value('#cpText'); op = pg.evaluate('window.__opened'); cp = pg.evaluate('window.__copied')
        pg.click('#cpBtn'); pg.wait_for_timeout(400); t2 = pg.input_value('#cpText')
        prompts[seed] = (t1, t2)
        check(f'[{prompt}] <=350, no people, no text/logos', len(t1) <= 350 and 'no people' in t1 and 'no text' in t1 and 'no logos' in t1 and 'no watermark' in t1, f'{len(t1)}: {t1}')
        check(f'[{prompt}] без имён/брендов', not BAD.search(t1) and not BAD.search(t2))
        check(f'[{prompt}] скопировано и открыта ссылка Perchance', cp == t1 and op == 'https://perchance.org/ai-text-to-image-generator', (op, cp == t1))
        check(f'[{prompt}] «Другой промпт» даёт другой текст, <=350', t2 != t1 and len(t2) <= 350 and 'no people' in t2, t2)
        # детерминизм: заново с счётчиком 0
        det[seed] = pg.evaluate("([s])=>{const ev=TSL.lastEvents;return [TSNC.coverPrompt(ev,0).text,TSNC.coverPrompt(ev,0).text,TSNC.coverPrompt(ev,1).text]}", [seed])
    check('детерминизм: тот же сид и счётчик = тот же промпт; совпадает с тем, что в окне', all(det[s][0] == det[s][1] == prompts[s][0] and det[s][2] == prompts[s][1] for s in det))
    first = [prompts[s][0].split('. Negative')[0] for s in prompts]
    check('разные треки = разные промпты', len(set(first)) == len(first), len(set(first)))
    sc = {pg.evaluate("([s])=>{return null}", [s]) for s in prompts}
    # статистика длины на 200 вариантов
    mx = pg.evaluate("()=>{const ev=TSL.lastEvents;let m=0,bad=0;for(let n=0;n<200;n++){const t=TSNC.coverPrompt(ev,n).text;m=Math.max(m,t.length);if(!/no people/.test(t))bad++;}return [m,bad];}")
    check('200 вариантов: длина <= 350 и всегда «no people»', mx[0] <= 350 and mx[1] == 0, mx)
    # ---- картинка ----
    pg.evaluate("async()=>{await TSL.generate('dark phonk',{seed:101,noStore:true});const ev=TSL.lastEvents;CLOUD.seed=ev.seed;CLOUD.local=true;window.coverFresh&&window.coverFresh();}"); pg.wait_for_timeout(1500)
    base_png = pg.evaluate("document.getElementById('cover').toDataURL('image/png')")
    n0 = len(reqs)
    pg.set_input_files('#cpFile', src); pg.wait_for_timeout(2500)
    info = pg.evaluate("()=>({c:TSNC.lastCover&&TSNC.lastCover.custom,w:document.getElementById('cover').width,h:document.getElementById('cover').height,flag:localStorage.getItem('ts_cimg'),pal:TSNC.lastCover&&TSNC.lastCover.palette,crop:TSNC.lastCover&&TSNC.lastCover.crop,ms:TSNC.lastCover&&TSNC.lastCover.ms,keys:Object.keys(localStorage).filter(k=>localStorage[k].length>2000)})")
    check('импорт: обложка 1080x1080, своя, флаг в localStorage (картинки в localStorage нет)', info['c'] and info['w'] == 1080 and info['h'] == 1080 and info['flag'] == '1' and not [k for k in info['keys'] if 'cimg' in k], info)
    cov = Image.open(io.BytesIO(base64.b64decode(pg.evaluate("document.getElementById('cover').toDataURL('image/png')").split(',')[1])))
    cov.convert('RGB').save(f'{SAMP}/cover_custom_1080.jpg', quality=90)
    pal = info['pal']; pm = [sum(pal[i][c] for i in (1, 2, 3)) / 3 for c in range(3)]
    ms_ = mean(Image.open(src)); mc = mean(cov)
    check('палитра сдвинута к треку (расстояние до палитры меньше, чем у исходника)', dist(mc, pm) < dist(ms_, pm) * .85, f'исх {dist(ms_, pm):.0f} -> обл {dist(mc, pm):.0f}; средний цвет {list(map(round, mc))} палитра {list(map(round, pm))}')
    lc = sum(mc) / 3; ls_ = sum(ms_) / 3
    check('мягко темнее исходника (тёмная эстетика)', lc < ls_, f'{ls_:.0f} -> {lc:.0f}')
    pg.evaluate("localStorage.setItem('ts_ctext','1')")
    tall = pg.evaluate("async()=>{const cv=document.createElement('canvas');const r=await TSNC.cover(cv,0,'ночь без адреса',{tall:true});return {w:cv.width,h:cv.height,custom:r&&r.custom,url:cv.toDataURL('image/png')};}")
    check('кадр 9:16 = 1080x1920, своя', tall['w'] == 1080 and tall['h'] == 1920 and tall['custom'], (tall['w'], tall['h']))
    pg.evaluate("localStorage.setItem('ts_ctext','0')")
    Image.open(io.BytesIO(base64.b64decode(tall['url'].split(',')[1]))).convert('RGB').save(f'{SAMP}/cover_custom_1080x1920_text.jpg', quality=90)
    check('умный кроп 9:16 берёт яркую деталь справа (левее центра не уходит)', pg.evaluate("async()=>{const c=document.createElement('canvas');const r=await TSNC.cover(c,0,'',{tall:true});return r.crop.sx}") > 450)
    # статичное зерно: два рендера идентичны
    same = pg.evaluate("async()=>{const a=document.createElement('canvas'),b=document.createElement('canvas');await TSNC.cover(a,0,'');await TSNC.cover(b,0,'');return a.toDataURL()===b.toDataURL();}")
    check('зерно статичное (два рендера побитово равны)', same)
    foreign = [r for r in reqs[n0:] if not r[1].startswith(f'http://127.0.0.1:{PORT}') and not r[1].startswith('data:') and not r[1].startswith('blob:') and not r[1].startswith('https://raw.githubusercontent.com/houlashdw/track-studio/main/app/lib/')]
    posts = [r for r in reqs if r[0] == 'POST']
    check('картинка не уходит в сеть (нет внешних запросов и POST)', not foreign and not posts, (foreign[:3], posts[:3]))
    sh = pg.evaluate("async()=>{const bl=await new Promise(o=>document.getElementById('cover').toBlob(o,'image/jpeg',.93));return bl.size}")
    check('«Поделиться»/PNG берут тот же canvas (#cover непустой JPEG)', sh > 20000, sh)
    # сохраняется между перезагрузками (IndexedDB)
    pg.reload(); pg.wait_for_function('!!window.TSL && !!window.TSNC', timeout=40000); pg.wait_for_timeout(800)
    r2 = pg.evaluate("async()=>{await TSL.generate('dark phonk',{seed:101,noStore:true});const ev=TSL.lastEvents;CLOUD.seed=ev.seed;CLOUD.local=true;const c=document.createElement('canvas');const r=await TSNC.cover(c,0,'');return {custom:!!(r&&r.custom),btn:!document.getElementById('cpReset').hidden}}")
    check('после перезагрузки картинка в IndexedDB, «Сброс» виден', r2['custom'] and r2['btn'], r2)
    pg.evaluate("document.getElementById('coverBox').hidden=false"); pg.click('#cpReset'); pg.wait_for_timeout(2000)
    r3 = pg.evaluate("async()=>{const c=document.createElement('canvas');const r=await TSNC.cover(c,0,'');return {style:r&&r.style,custom:!!(r&&r.custom),flag:localStorage.getItem('ts_cimg'),hidden:document.getElementById('cpReset').hidden}}")
    check('сброс: рисованная обложка, флаг 0', not r3['custom'] and r3['flag'] == '0' and r3['style'] != 'photo' and r3['hidden'], r3)
    again = pg.evaluate("document.getElementById('cover').toDataURL('image/png')")
    check('после сброса #cover побитово равен обложке до импорта', again == base_png)
    check('ошибок консоли нет', not errs, errs[:3])
    b.close()
shutil.rmtree(OUT, ignore_errors=True)
print(f'\n{sum(res)}/{len(res)} OK; образцы: {SAMP}')
sys.exit(0 if all(res) else 1)
