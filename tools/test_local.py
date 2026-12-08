#!/usr/bin/env python3
"""Проверка локального режима без телефона: рендерит треки в headless Chromium (настоящий app/index.html), считает метрики.
Запуск: python3 tools/test_local.py [папка_вывода]   (нужны playwright, numpy, soundfile, ffmpeg; Chrome — /usr/bin/google-chrome или CHROME=...)"""
import sys, os, json, base64, re, subprocess, threading, http.server, functools
import numpy as np, soundfile as sf
from playwright.sync_api import sync_playwright
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app')
OUT = sys.argv[1] if len(sys.argv) > 1 else '/tmp/local_out'; os.makedirs(OUT, exist_ok=True)
PROMPTS = [('phonk', 'darkphonk'), ('glitchcore', 'glitchcore'), ('hyperpop dreamy', 'hyperpop'), ('rage', 'rage'), ('plugg', 'plugg'), ('lofi chill', 'lofi'), ('drill', 'drill'), ('jumpstyle', 'jump'), ('cinematic piano', 'cinematic'), ('breakbeat', 'dnb'), ('ambient', 'ambient'), ('experimental', 'experimental')]; SEEDS = [101, 102]   # 2 сида × 12 профилей = 24
RUNS = [(pr, sd + (0 if k == 0 else 100 * k), f'{tag}_{sd + (0 if k == 0 else 100 * k)}') for k, (pr, tag) in enumerate(PROMPTS) for sd in SEEDS]
# v6: пары «одинаковый сид, разные слова про искажения» + крайние промпты (биткраш/шум/кассета)
PAIRS = [('phonk distort dirty', 'phonk clean', 'darkphonk'), ('rage distort dirty', 'rage clean', 'rage')]
EXTRA = [(a, sd, f'{pid}-dirty_{sd}') for a, b, pid in PAIRS for sd in (101, 102)] + [(b, sd, f'{pid}-clean_{sd}') for a, b, pid in PAIRS for sd in (101, 102)] + [('glitchcore bitcrush noisy', 301, 'glitchcore-crush_301'), ('lofi cassette noisy', 302, 'lofi-cass_302'), ('clean soft phonk', 303, 'darkphonk-cleansoft_303'), ('ambient clean soft', 304, 'ambient-cleansoft_304')]
RUNS = RUNS + EXTRA
if len(sys.argv) > 2: RUNS = RUNS[:int(sys.argv[2])]
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a, **k): pass
H = functools.partial(Q, directory=ROOT)
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
url = f'http://127.0.0.1:{srv.server_port}/index.html'; LIBURL = f'http://127.0.0.1:{srv.server_port}/lib/'
JS = """async([pr,seed])=>{const r=await TSL.generate(pr,{seed,noStore:true});const b=TSL.wavBlob(r.L,r.R),u=new Uint8Array(await b.arrayBuffer());let s='';for(let i=0;i<u.length;i+=32768)s+=String.fromCharCode.apply(null,u.subarray(i,i+32768));const m=performance.memory?performance.memory.usedJSHeapSize/1048576:0;const mut={};for(const n of Object.values(r.info.instM)){if(n!=='-'&&TSL.PRE[n])mut[n]=TSL.PRE[n]}return{info:r.info,b64:btoa(s),heap:m,cache:TSL.cacheStats(),mut}}"""
def rss():   # суммарный RSS всех процессов chrome (страница + рендерер + GPU), МБ
    try:
        import psutil; return sum(q.memory_info().rss for q in psutil.process_iter(['name']) if 'chrome' in (q.info['name'] or '').lower()) / 1048576
    except Exception: return 0
def sampler():
    import time
    while not STOP: MEM['rss'] = max(MEM['rss'], rss()); time.sleep(.25)
STOP = False
MEM = {'heap': 0, 'rss': 0, 'cache': 0, 'cacheN': 0}
res = {}; MUTS = {}
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox', '--enable-precise-memory-info', '--js-flags=--expose-gc'])
    threading.Thread(target=sampler, daemon=True).start(); ctx = b.new_context(); ctx.add_init_script(f"window.TS_LIB_BASE='{LIBURL}'"); pg = ctx.new_page(); pg.on('pageerror', lambda e: print('PAGE ERROR', str(e)[:200])); pg.goto(url); pg.wait_for_function('window.TSL', timeout=20000)
    for pr, seed, name in RUNS:
        r = pg.evaluate(JS, [pr, seed]); open(f'{OUT}/{name}.wav', 'wb').write(base64.b64decode(r['b64'])); res[name] = r['info']; MUTS[name] = r['mut']; MEM['heap'] = max(MEM['heap'], r['heap']); MEM['cache'] = max(MEM['cache'], r['cache']['mb'], r['cache']['peakMB']); MEM['cacheN'] = max(MEM['cacheN'], r['cache']['n'])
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
    good = (not sil) and clip == 0 and tp <= -0.5 and -12.5 <= I <= -8.5 and 55 <= len(x) / sr <= 150 and hook > low and 35 <= inf['nBuf'] <= 75 and (inf['ms'] <= 10000 or name == RUNS[0][2]) and inf['pid'] == name.split('_')[0].split('-')[0] and inf['nLayers'] <= 14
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
        # одинаковый сид = нарочная пара «слова про грязь» (отличается только цвет) — не считаем
        if cor > .6 and dch < .2 and dsp < .3 and names[i].split('_')[-1] != names[j].split('_')[-1]: print('  ^ слишком похожи', names[i], names[j]); ok = False
prs.sort(); print('\nразличия между треками (хрома-расстояние / спектр / корреляция онсетов), 5 самых близких пар из', len(prs), ':')
for _, a, c, dch, dsp, cor in prs[:5]: print(f'  {a:16s} {c:16s} хрома {dch:.2f} спектр {dsp:.2f} онсеты {cor:.2f}')
print(f'  среднее: хрома {np.mean([q[3] for q in prs]):.2f}, спектр {np.mean([q[4] for q in prs]):.2f}, макс. корреляция онсетов {max(q[5] for q in prs):.2f}')
print(f'\nуникальных комбинаций (паки, 808, тембры, fx): {len(combos)} из {len(RUNS)}; троек паков: {len(packs_s)}; файлов сэмплов в сумме: {len(files)}; пресетов использовано: {len(presets)}; fx-цепочек: {len(fxs)}; 808: {b8s}')
print(f'сборка: среднее {np.mean(times):.1f} с, макс {max(times):.1f} с; сэмплов на трек: {np.mean(bufs):.1f} (макс {max(bufs)}); LUFS {min(lufss):.1f}..{max(lufss):.1f}')
print(f'память: куча JS макс {MEM["heap"]:.0f} МБ, RSS chrome макс {MEM["rss"]:.0f} МБ, кэш декодированных буферов макс {MEM["cacheN"]} шт / {MEM["cache"]:.1f} МБ')
allp = sorted(set(src_of.values())); print(f'\nпаки задействованы в 24 треках (по реально использованным файлам): {len(srcs_used & set(allp))}/{len(allp)} = {100*len(srcs_used & set(allp))/len(allp):.0f}%; brk_00 в {brk_n} треках; живых инструментов (lib) в {len(lib_inst)} вариантах: {sorted(lib_inst)}; lib МБ/трек среднее {np.mean(libMB):.2f}')

# ---------- профили: различимость между профилями и согласованность внутри ----------
import itertools, subprocess as sp
AJ = os.environ.get('AUDIT_JSON', '/tmp/_preset_audit.json')
if not os.path.exists(AJ): sp.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'preset_audit.py'), '--json', AJ], capture_output=True)
aud = {x['name']: x['m'] for x in json.load(open(AJ))}; feat = {it['f']: it for c, v in smp_ix.items() if c != '_credits' for it in v}; roleOf = {it['f']: c for c, v in smp_ix.items() if c != '_credits' for it in v}
def cent(m, sr):
    n = 4096; fr = np.fft.rfftfreq(n, 1 / sr); cs = []
    for i in range(0, len(m) - n, n * 4): S = np.abs(np.fft.rfft(m[i:i + n] * np.hanning(n))); cs.append((S * fr).sum() / (S.sum() + 1e-9))
    return float(np.mean(cs))
rmean = {}   # средний log2-центроид по роли (пресеты — по первой букве роли, сэмплы — по папке): элементы сравниваем с нормой своей роли
for x in json.load(open(AJ)):
    if x['role'][0] != 'T': rmean.setdefault('p' + x['role'][0], []).append(np.log2(x['m']['cen']))
for f_, c_ in roleOf.items():
    if feat[f_].get('ct') and c_ in ('hat', 'ohat', 'crash', 'snare', 'clap', 'perc'): rmean.setdefault('s' + c_, []).append(np.log2(feat[f_]['ct']))
rmean = {k: float(np.mean(v)) for k, v in rmean.items()}; role1 = {n_: json.load(open(AJ)) for n_ in ()}
arole = {x['name']: x['role'][0] for x in json.load(open(AJ))}
prof = {}; elems = {}
for pr, seed, name in RUNS:
    inf = res[name]; x, sr = sf.read(f'{OUT}/{name}.wav'); pid = inf['pid']
    ps = [v for k, v in inf['inst'].items() if v != '-' and v in aud and k != 'bass']; pc = [np.log2(aud[v]['cen']) - rmean['p' + arole[v]] for v in ps]
    sc = [np.log2(feat[f]['ct']) - rmean['s' + roleOf[f]] for f in inf['samples'] if roleOf.get(f) in ('hat', 'ohat', 'crash', 'snare', 'clap', 'perc') and feat.get(f, {}).get('ct')]
    el = pc + sc; elems[name] = el
    prof.setdefault(pid, []).append(dict(name=name, bpm=inf['bpm'], cen=cent(x.mean(1), sr), presets=set(ps), sd_pre=float(np.std(pc)), sd_smp=float(np.std(sc)), sd_all=float(np.std(el)), mean_smp=float(np.mean(sc)), mean_pre=float(np.mean(pc)), acc=inf['accent'], nl=inf['nLayers'], tex=inf['tex']))
print('\nпрофили (2 сида): темп | центроид трека Гц | отклонение яркости от нормы роли (сэмплы / пресеты, октав) | разброс внутри трека (пресеты / сэмплы / всё, октав) | слои | акцент')
for pid, L in prof.items():
    print(f'  {pid:13s} bpm {"/".join(str(q["bpm"]) for q in L):8s} цент {"/".join(str(int(q["cen"])) for q in L):10s} яркость {np.mean([q["mean_smp"] for q in L]):+.2f}/{np.mean([q["mean_pre"] for q in L]):+.2f}  разброс {np.mean([q["sd_pre"] for q in L]):.2f}/{np.mean([q["sd_smp"] for q in L]):.2f}/{np.mean([q["sd_all"] for q in L]):.2f}  слоёв {"/".join(str(q["nl"]) for q in L)}  акцент {[q["acc"] for q in L]}')
tm = {p_: np.mean([q['bpm'] for q in L]) for p_, L in prof.items()}; tc = {p_: np.mean([q['cen'] for q in L]) for p_, L in prof.items()}; ts = {p_: np.mean([q['mean_smp'] for q in L]) for p_, L in prof.items()}
jac = lambda a, b: 1 - len(a & b) / max(1, len(a | b))
within = [jac(L[0]['presets'], L[1]['presets']) for L in prof.values() if len(L) > 1]; between = [jac(a[0]['presets'], b[0]['presets']) for a, b in itertools.combinations(prof.values(), 2)]
print(f'различимость профилей: темп (мин..макс среднего) {min(tm.values()):.0f}..{max(tm.values()):.0f}, центроид трека {min(tc.values()):.0f}..{max(tc.values()):.0f} Гц (σ {np.std(list(tc.values())):.0f}), яркость сэмплов σ между профилями {np.std(list(ts.values())):.2f} окт; расстояние наборов пресетов (Жаккар) внутри профиля {np.mean(within):.2f} / между профилями {np.mean(between):.2f}')
rng = np.random.default_rng(1); pool = [e for el in elems.values() for e in el]; lens = [len(el) for el in elems.values()]
ctrl = np.mean([np.std(rng.choice(pool, size=l)) for _ in range(200) for l in lens]); mine = np.mean([np.std(el) for el in elems.values()])
print(f'согласованность: разброс отклонений яркости элементов трека (от нормы роли) {mine:.2f} окт против {ctrl:.2f} у случайной сборки из тех же элементов (отношение {mine / ctrl:.2f}; <1 = элементы подобраны под один характер)')
print(f'слоёв одновременно (хук) макс {max(res[n]["nLayers"] for n in names)}; акцентов у {sum(1 for n in names if res[n]["accent"])} из {len(names)}; кэш нот стека макс {max(res[n]["scache"]["mb"] for n in names)} МБ')
ok &= mine < ctrl and np.mean(between) > np.mean(within)

# ---------- v6: искажения по промпту и эволюция тембров по секциям ----------
def hfshare(m, sr, f0=5000):
    n = 4096; fr = np.fft.rfftfreq(n, 1 / sr); hi = tot = 0; fl = []
    for i in range(0, len(m) - n, n * 2):
        S = np.abs(np.fft.rfft(m[i:i + n] * np.hanning(n))) ** 2; hi += S[fr > f0].sum(); tot += S.sum(); k = (fr > 30) & (fr < 16000); p_ = S[k] + 1e-12; fl.append(10 * np.log10(np.exp(np.log(p_).mean()) / p_.mean()))
    return hi / tot, float(np.mean(fl))
crest = lambda m: 20 * np.log10(np.abs(m).max() / np.sqrt((m ** 2).mean()))
print('\nИСКАЖЕНИЯ ПО ПРОМПТУ (один сид; dirty vs clean): crest дБ | доля энергии >5 кГц, дБ | плоскость спектра (flatness, дБ; выше = больше гармоник/шума) | типы | сила dk | цвет мастера')
dm = {}
for a, b, pid in PAIRS:
    for sd in (101, 102):
        nd, nc = f'{pid}-dirty_{sd}', f'{pid}-clean_{sd}'; row = []
        for nm in (nd, nc):
            x, sr = sf.read(f'{OUT}/{nm}.wav'); m = x.mean(1); h, fl = hfshare(m, sr); row.append((crest(m), 10 * np.log10(h + 1e-12), fl, res[nm]['dist']))
        dm[(pid, sd)] = row
        print(f'  {pid:10s} {sd}: dirty crest {row[0][0]:.1f} hf {row[0][1]:.1f} flat {row[0][2]:.1f} | clean crest {row[1][0]:.1f} hf {row[1][1]:.1f} flat {row[1][2]:.1f} | dirty типы {row[0][3]["types"]} dk {row[0][3]["dk"]} мастер {row[0][3]["master"]}; clean типы {row[1][3]["types"]} dk {row[1][3]["dk"]} мастер {row[1][3]["master"]}')
dd = lambda i: np.mean([v[0][i] - v[1][i] for v in dm.values()])
print(f'  среднее dirty − clean: crest {dd(0):+.2f} дБ, HF {dd(1):+.2f} дБ, flatness {dd(2):+.2f} дБ')
ok &= sum(1 for v in dm.values() if v[0][0] < v[1][0] - .5) >= 3 and all(v[0][3]['dk'] > v[1][3]['dk'] * 3 for v in dm.values()) and all(not v[1][3]['master'] for v in dm.values())   # главный индикатор — crest ниже у dirty (HF-доля и flatness информативны: тёмная лента/лампа дают больше низов)
tyc = {}; xf = {}
for n in names:
    for t in res[n]['dist']['types']: tyc[t] = tyc.get(t, 0) + 1
    for t in res[n]['dist']['xfx']: xf[t] = xf.get(t, 0) + 1
print('  типы искажений по трекам (шт.):', tyc, '| события gate/revtail/freeze:', xf, '| sweep:', sum(1 for n in names if res[n]['dist']['sweep']), '| noise:', sum(1 for n in names if res[n]['dist']['noise']), '| мастер-цвет:', sorted({str((res[n]['dist']['master'] or ['-'])[0]) for n in names}))
for nm in ('lofi-cass_302', 'glitchcore-crush_301'):
    if nm in res: print('  ', nm, res[nm]['dist'])
def inten(p):
    fx = p['fx']; d = fx.get('dist'); return (d[1] if d else 0) + 2 * (fx.get('ens') or [0, 0, 0])[2] + .12 * len(p['L']) + (.15 if any(l.get('oc') == 12 and i > 0 for i, l in enumerate(p['L'])) else 0)
prog = []; hk1 = hk2 = 0; ns = 0; lv = set(); dst = []
def pv(p):
    fx = p['fx']; L = p['L']; d = fx.get('dist'); return np.array([fx.get('sat', 0) / 4.8, (fx.get('lp') or [0])[0] / 6500, fx.get('tilt', 0) / 4, (fx.get('ens') or [0, 0, 0])[2] / .5, (fx.get('amb') or [0])[0] / .5, d[1] if d else 0, len(L) / 5, np.mean([l['g'] for l in L]), np.mean([abs(l.get('pan', 0)) for l in L]), np.mean([abs(l.get('dc', 0)) for l in L]) / 14, 1.0 * bool(fx.get('flg')), 1.0 * bool(fx.get('phs')), 1.0 * bool(fx.get('apan')), 1.0 * bool(fx.get('fmt'))])
for n in names:
    im = res[n]['instM']; M = MUTS[n]; v0, h1, h2, bk = (M.get(im[k]) for k in ('lead', 'hook', 'hook2', 'brk'))
    if not (v0 and h1 and h2): continue
    ns += 1; a, b_, c = inten(v0), inten(h1), inten(h2); hk1 += b_ >= a - 1e-9; hk2 += c >= b_ - 1e-9; dst.append((float(np.linalg.norm(pv(v0) - pv(h1))), float(np.linalg.norm(pv(h1) - pv(h2))), float(np.linalg.norm(pv(v0) - pv(bk))) if bk else 0))
    lv.update([im['lead'], im['hook'], im['hook2'], im['brk']])
print(f'эволюция по секциям: треков {ns}; хук ≥ куплета по «интенсивности» (драйв+ширина+слои) у {hk1}/{ns}, хук2 ≥ хук1 у {hk2}/{ns}; расстояние параметров куплет→хук {np.mean([d[0] for d in dst]):.2f}, хук→хук2 {np.mean([d[1] for d in dst]):.2f}, куплет→брейк {np.mean([d[2] for d in dst]):.2f}; уникальных вариантов лида на {len(names)} треков: {len(lv)}; поколение лида {sorted({res[n]["evo"]["gen"] for n in names})}')
ok &= hk1 >= .85 * ns and hk2 >= .85 * ns and all(d[0] > .05 and d[1] > .02 for d in dst) if ns else ok
print('sweep-мутации: слоёв ≤14 у', sum(1 for n in names if res[n]['nLayers'] <= 14), 'из', len(names))

print('кэш Cache API (сеть lib оборвана): lib', OFF['cached'], '| из кэша', OFF['cached_hit'])
print('мёртвый адрес lib + пустой кэш: lib', OFF['dead'], '| тембры', OFF['dead_inst'], '| сборка', OFF['dead_ms'] / 1000, 'с | wav байт', OFF['dead_len'])
ok &= bool(OFF['cached']) and OFF['cached_hit'] > 0 and not (OFF['dead'] and OFF['dead']['inst']) and OFF['dead_len'] > 1e6
print('\nИТОГ:', 'всё в норме' if ok else 'есть замечания'); os.remove(f'{OUT}/_seg.wav'); sys.exit(0 if ok else 1)
