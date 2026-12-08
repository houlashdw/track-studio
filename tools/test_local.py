#!/usr/bin/env python3
"""Проверка локального режима без телефона: рендерит треки в headless Chromium (настоящий app/index.html), считает метрики.
Запуск: python3 tools/test_local.py [папка_вывода]   (нужны playwright, numpy, soundfile, ffmpeg; Chrome — /usr/bin/google-chrome или CHROME=...)"""
import sys, os, json, base64, re, subprocess, threading, http.server, functools
import numpy as np, soundfile as sf
from playwright.sync_api import sync_playwright
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app')
OUT = sys.argv[1] if len(sys.argv) > 1 else '/tmp/local_out'; os.makedirs(OUT, exist_ok=True)
PROMPTS = [('', 'free'), ('trap', 'trap'), ('drill', 'drill'), ('lofi', 'lofi'), ('jumpstyle', 'jump'), ('breakbeat', 'break')]; SEEDS = [101, 102, 103, 104]   # 4 сида × 6 подсказок = 24
RUNS = [(pr, sd + (0 if k == 0 else 100 * k), f'{tag}_{sd + (0 if k == 0 else 100 * k)}') for k, (pr, tag) in enumerate(PROMPTS) for sd in SEEDS]
if len(sys.argv) > 2: RUNS = RUNS[:int(sys.argv[2])]
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a, **k): pass
H = functools.partial(Q, directory=ROOT)
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
url = f'http://127.0.0.1:{srv.server_port}/index.html'; LIBURL = f'http://127.0.0.1:{srv.server_port}/lib/'
JS = """async([pr,seed])=>{const r=await TSL.generate(pr,{seed});const b=TSL.wavBlob(r.L,r.R),u=new Uint8Array(await b.arrayBuffer());let s='';for(let i=0;i<u.length;i+=32768)s+=String.fromCharCode.apply(null,u.subarray(i,i+32768));const m=performance.memory?performance.memory.usedJSHeapSize/1048576:0;return{info:r.info,b64:btoa(s),heap:m,cache:TSL.cacheStats()}}"""
def rss():   # суммарный RSS всех процессов chrome (страница + рендерер + GPU), МБ
    try:
        import psutil; return sum(q.memory_info().rss for q in psutil.process_iter(['name']) if 'chrome' in (q.info['name'] or '').lower()) / 1048576
    except Exception: return 0
def sampler():
    import time
    while not STOP: MEM['rss'] = max(MEM['rss'], rss()); time.sleep(.25)
STOP = False
MEM = {'heap': 0, 'rss': 0, 'cache': 0, 'cacheN': 0}
res = {}
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox', '--enable-precise-memory-info', '--js-flags=--expose-gc'])
    threading.Thread(target=sampler, daemon=True).start(); ctx = b.new_context(); ctx.add_init_script(f"window.TS_LIB_BASE='{LIBURL}'"); pg = ctx.new_page(); pg.on('pageerror', lambda e: print('PAGE ERROR', str(e)[:200])); pg.goto(url); pg.wait_for_function('window.TSL', timeout=20000)
    for pr, seed, name in RUNS:
        r = pg.evaluate(JS, [pr, seed]); open(f'{OUT}/{name}.wav', 'wb').write(base64.b64decode(r['b64'])); res[name] = r['info']; MEM['heap'] = max(MEM['heap'], r['heap']); MEM['cache'] = max(MEM['cache'], r['cache']['mb'], r['cache']['peakMB']); MEM['cacheN'] = max(MEM['cacheN'], r['cache']['n'])
    # --- кэш и офлайн: те же сиды с оборванной сетью для lib (кэш Cache API уже тёплый) и с пустым кэшем + мёртвым адресом
    OFF = {}
    pg.route('**/lib/**', lambda r: r.abort()); pg.evaluate('()=>{TSL.LIB.idx=null;TSL.LIB.t=0;TSL.LIB.pcm.clear();TSL.LIB.hit=0}')
    r = pg.evaluate(JS, ['dark piano', 403]); OFF['cached'] = r['info']['lib']; OFF['cached_hit'] = r['info']['lib'] and r['info']['lib']['hit']; pg.unroute('**/lib/**')
    ctx2 = b.new_context(); ctx2.add_init_script("window.TS_LIB_BASE='http://127.0.0.1:9/lib/'"); pg2 = ctx2.new_page(); pg2.goto(url); pg2.wait_for_function('window.TSL', timeout=20000)
    r = pg2.evaluate(JS, ['dark piano', 403]); OFF['dead'] = r['info']['lib']; OFF['dead_inst'] = r['info']['rtys']; OFF['dead_ms'] = r['info']['ms']; x2 = np.frombuffer(base64.b64decode(r['b64']), dtype=np.uint8); OFF['dead_len'] = len(x2)
    STOP = True; b.close()
def ff_loud(path):
    t = subprocess.run(['ffmpeg', '-nostats', '-i', path, '-af', 'ebur128=peak=true', '-f', 'null', '-'], capture_output=True, text=True).stderr
    return float(re.findall(r'I:\s+(-?[\d.]+) LUFS', t)[-1]), float(re.findall(r'Peak:\s+(-?[\d.]+) dBFS', t)[-1])
def finger(m, sr):   # хрома + средние лог-спектр + онсет-огибающая
    n = 4096; fr = np.fft.rfftfreq(n, 1 / sr); ch = np.zeros(12); lm = np.zeros(24); env = []
    for i in range(0, len(m) - n, n // 2):
        S = np.abs(np.fft.rfft(m[i:i + n] * np.hanning(n))); env.append(S[(fr > 2000)].sum())
        k = (fr > 80) & (fr < 2000); ch += np.bincount((np.round(12 * np.log2(fr[k] / 261.63)) % 12).astype(int), weights=S[k], minlength=12)
        e = np.logspace(1.3, 4.3, 25); lm += np.array([S[(fr >= e[j]) & (fr < e[j + 1])].sum() for j in range(24)])
    env = np.diff(np.array(env)); env[env < 0] = 0; return ch / ch.sum(), np.log(lm / lm.sum() + 1e-9), env
smp_ix = json.load(open(os.path.join(ROOT, 'smp', 'index.json'))); src_of = {it['f']: it['src'] for c, v in smp_ix.items() if c != '_credits' for it in v}
ok = True; fps = {}; srcs_used = set(); brk_n = 0; lib_inst = {}; libMB = []; combos = set(); packs_s = set(); files = set(); presets = set(); fxs = set(); b8s = {}; times = []; bufs = []; lufss = []
for pr, seed, name in RUNS:
    path = f'{OUT}/{name}.wav'; x, sr = sf.read(path); m = x.mean(1); I, tp = ff_loud(path); inf = res[name]
    pk = 20 * np.log10(np.abs(x).max()); clip = int((np.abs(x) >= .999).sum()); sil = np.abs(x).max() < 1e-3
    secs = []
    for s_ in inf['secs']:
        seg = x[int(s_['t0'] * sr):int(s_['t1'] * sr)]; sf.write(f'{OUT}/_seg.wav', seg, sr); secs.append((s_['name'], ff_loud(f'{OUT}/_seg.wav')[0]))
    hook = np.mean([l for n, l in secs if n == 'hook']); low = np.mean([l for n, l in secs if n in ('intro', 'verse', 'break', 'outro')])
    soft = 'пианино' in pr or 'lofi' in pr
    good = (not sil) and clip == 0 and tp <= -0.5 and -12.5 <= I <= -8.5 and 55 <= len(x) / sr <= 150 and hook > low and 35 <= inf['nBuf'] <= 75 and inf['ms'] <= 6500
    ok &= good; fps[name] = finger(m, sr)
    iv = inf['inst']; combos.add((tuple(inf['packs']), inf['b8'], iv['lead'], iv['hook'], iv['counter'], iv['pad'], iv['arp'], inf['fx'])); packs_s.add(tuple(inf['packs'])); files.update(inf['samples']); presets.update(v for v in iv.values() if v != '-'); fxs.add(inf['fx']); b8s[inf['b8']] = b8s.get(inf['b8'], 0) + 1
    srcs_used.update(src_of.get(f) for f in inf['samples']); brk_n += 'brk_00.ogg' in inf['samples']; lib_inst.update({k: 1 for k in (inf['lib'] or {}).get('inst', [])}); libMB.append((inf['lib'] or {}).get('mb', 0))
    times.append(inf['ms'] / 1000); bufs.append(inf['nBuf']); lufss.append(I)
    print(('OK  ' if good else 'FAIL'), name, '| сид', inf['seed'], inf['bpm'], 'bpm', inf['key'], inf['genre'], '| паки', inf['kit'], f"({inf['nPacks']})", '| 808', inf['b8'], '| fx', inf['fx'], '| мотив', inf['mkind'])
    print(f'     тембры: ' + ' '.join(f'{k}={v}' for k, v in iv.items()) + f' | сэмплов {inf["nBuf"]} ({inf["bufMB"]} МБ) | живые: {(inf["lib"] or {}).get("inst")} {(inf["lib"] or {}).get("n")} файлов {(inf["lib"] or {}).get("mb")} МБ | brk {inf["brkOn"]}')
    print(f'     длит {len(x)/sr:.1f} с, пик {pk:.2f} dBFS, истинный пик {tp:.1f}, LUFS {I:.1f}, клипов {clip}, сборка {inf["ms"]/1000:.1f} с | секции LUFS: ' + ' '.join(f'{n} {l:.1f}' for n, l in secs))
names = list(fps); prs = []
for i in range(len(names)):
    for j in range(i + 1, len(names)):
        a, c = fps[names[i]], fps[names[j]]; n = min(len(a[2]), len(c[2])); cor = np.corrcoef(a[2][:n], c[2][:n])[0, 1]
        dch = np.abs(a[0] - c[0]).sum(); dsp = np.abs(a[1] - c[1]).mean(); prs.append((dch + dsp, names[i], names[j], dch, dsp, cor))
        if cor > .6 and dch < .2 and dsp < .3: print('  ^ слишком похожи', names[i], names[j]); ok = False
prs.sort(); print('\nразличия между треками (хрома-расстояние / спектр / корреляция онсетов), 5 самых близких пар из', len(prs), ':')
for _, a, c, dch, dsp, cor in prs[:5]: print(f'  {a:16s} {c:16s} хрома {dch:.2f} спектр {dsp:.2f} онсеты {cor:.2f}')
print(f'  среднее: хрома {np.mean([q[3] for q in prs]):.2f}, спектр {np.mean([q[4] for q in prs]):.2f}, макс. корреляция онсетов {max(q[5] for q in prs):.2f}')
print(f'\nуникальных комбинаций (паки, 808, тембры, fx): {len(combos)} из {len(RUNS)}; троек паков: {len(packs_s)}; файлов сэмплов в сумме: {len(files)}; пресетов использовано: {len(presets)}; fx-цепочек: {len(fxs)}; 808: {b8s}')
print(f'сборка: среднее {np.mean(times):.1f} с, макс {max(times):.1f} с; сэмплов на трек: {np.mean(bufs):.1f} (макс {max(bufs)}); LUFS {min(lufss):.1f}..{max(lufss):.1f}')
print(f'память: куча JS макс {MEM["heap"]:.0f} МБ, RSS chrome макс {MEM["rss"]:.0f} МБ, кэш декодированных буферов макс {MEM["cacheN"]} шт / {MEM["cache"]:.1f} МБ')
allp = sorted(set(src_of.values())); print(f'\nпаки задействованы в 24 треках (по реально использованным файлам): {len(srcs_used & set(allp))}/{len(allp)} = {100*len(srcs_used & set(allp))/len(allp):.0f}%; brk_00 в {brk_n} треках; живых инструментов (lib) в {len(lib_inst)} вариантах: {sorted(lib_inst)}; lib МБ/трек среднее {np.mean(libMB):.2f}')
print('кэш Cache API (сеть lib оборвана): lib', OFF['cached'], '| из кэша', OFF['cached_hit'])
print('мёртвый адрес lib + пустой кэш: lib', OFF['dead'], '| тембры', OFF['dead_inst'], '| сборка', OFF['dead_ms'] / 1000, 'с | wav байт', OFF['dead_len'])
ok &= bool(OFF['cached']) and OFF['cached_hit'] > 0 and not (OFF['dead'] and OFF['dead']['inst']) and OFF['dead_len'] > 1e6
print('\nИТОГ:', 'всё в норме' if ok else 'есть замечания'); os.remove(f'{OUT}/_seg.wav'); sys.exit(0 if ok else 1)
