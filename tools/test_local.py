#!/usr/bin/env python3
"""Проверка локального режима (v8, геном) без телефона: рендерит треки в headless Chromium (настоящий app/index.html), считает метрики.
Запуск: python3 tools/test_local.py [папка_вывода] [N первых]   (нужны playwright, numpy, soundfile, ffmpeg; Chrome — /usr/bin/google-chrome или CHROME=...)
Проверяет: длительность, пик/LUFS/клипы, хук > остальное, время сборки, память, что ВСЕ тембры собраны геномом (ни один готовый пресет не звучит как есть), отсутствие fmt/padVox,
когерентность (разброс яркости элементов против случайной сборки), попарное различие отпечатков (хрома/спектр/онсеты), офлайн-замену lib."""
import sys, os, json, base64, re, subprocess, threading, http.server, functools, itertools
import numpy as np, soundfile as sf
from playwright.sync_api import sync_playwright
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app')
OUT = sys.argv[1] if len(sys.argv) > 1 else '/tmp/local_out'; os.makedirs(OUT, exist_ok=True)
PROMPTS = ['', 'dark', 'soft', 'glitch', 'distort', 'bitcrush', 'bright', 'piano', 'fast', 'slow', 'jump', 'break', 'lofi', 'dark glitch distort', 'soft piano lofi slow', 'bright fast hyperpop', 'phonk', 'rage distort', 'drill', 'ambient', 'cinematic piano', 'experimental', 'major bell', 'plugg soft', 'acoustic guitar', 'electric guitar', 'distorted guitar', 'digital keyboard', 'ambient no drums', 'ambient pad drone']
SEEDS = [101, 202]
CONCEPT = ['ghoul anime Tokyo Battle', 'romantic backrooms silent hill', 'дождь Токио ночью', 'заброшенный лагерь', 'cute pink magical girl', 'vampire waltz', 'nes dungeon boss', 'heavy 808 trap', 'drill slide 808']   # v9: ассоциативные + басовые подсказки
RUNS = [(pr, sd, f'{(pr or "free").replace(" ", "-")}_{sd}') for pr in PROMPTS for sd in SEEDS] + [(pr, 404, f'c_{pr.replace(" ", "-")}_404') for pr in CONCEPT] + [('', 303, 'free_303'), ('dark', 303, 'dark_303'), ('lofi', 303, 'lofi_303'), ('jump', 303, 'jump_303')]
if len(sys.argv) > 2: RUNS = RUNS[:int(sys.argv[2])]
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a, **k): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=ROOT)); threading.Thread(target=srv.serve_forever, daemon=True).start()
url = f'http://127.0.0.1:{srv.server_port}/index.html'; LIBURL = f'http://127.0.0.1:{srv.server_port}/lib/'
JS = """async([pr,seed,hist])=>{const H=hist?JSON.parse(hist):null;const r=await TSL.generate(pr,{seed,noStore:true});const b=TSL.wavBlob(r.L,r.R),u=new Uint8Array(await b.arrayBuffer());let s='';for(let i=0;i<u.length;i+=32768)s+=String.fromCharCode.apply(null,u.subarray(i,i+32768));const m=performance.memory?performance.memory.usedJSHeapSize/1048576:0;
 const chk={};for(const [k,n] of Object.entries(r.info.instM)){if(n==='-'||!TSL.PRE[n])continue;const p=TSL.PRE[n];chk[k]={root:TSL.rootOf(n),gen:!!p.gcal,fmt:!!(p.fx&&p.fx.fmt),vox:TSL.leaves(n).some(x=>x.n==='padVox'),toy:TSL.isToy(n),br:TSL.instBr(p),nl:p.L?p.L.length:1}}
 return{info:r.info,b64:btoa(s),heap:m,cache:TSL.cacheStats(),chk}}"""
def rss():
    try:
        import psutil; return sum(q.memory_info().rss for q in psutil.process_iter(['name']) if 'chrome' in (q.info['name'] or '').lower()) / 1048576
    except Exception: return 0
STOP = False; MEM = {'heap': 0, 'rss': 0, 'cache': 0, 'cacheN': 0}
def sampler():
    import time
    while not STOP: MEM['rss'] = max(MEM['rss'], rss()); time.sleep(.25)
res = {}; CHK = {}
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox', '--enable-precise-memory-info', '--js-flags=--expose-gc'])
    threading.Thread(target=sampler, daemon=True).start(); ctx = b.new_context(); ctx.add_init_script(f"window.TS_LIB_BASE='{LIBURL}'"); pg = ctx.new_page(); pg.on('pageerror', lambda e: print('PAGE ERROR', str(e)[:200])); pg.goto(url); pg.wait_for_function('!!window.TSL', timeout=30000)
    for pr, seed, name in RUNS:
        r = pg.evaluate(JS, [pr, seed, None]); open(f'{OUT}/{name}.wav', 'wb').write(base64.b64decode(r['b64'])); res[name] = r['info']; CHK[name] = r['chk']; MEM['heap'] = max(MEM['heap'], r['heap']); MEM['cache'] = max(MEM['cache'], r['cache']['mb']); MEM['cacheN'] = max(MEM['cacheN'], r['cache']['n'])
    OFF = {}
    pg.route('**/lib/**', lambda r: r.abort()); pg.evaluate('()=>{TSL.LIB.idx=null;TSL.LIB.t=0;TSL.LIB.pcm.clear();TSL.LIB.hit=0}')
    r = pg.evaluate(JS, ['dark piano', 403, None]); OFF['cached'] = r['info']['lib']; OFF['cached_hit'] = r['info']['lib'] and r['info']['lib']['hit']; pg.unroute('**/lib/**')
    ctx2 = b.new_context(); ctx2.add_init_script("window.TS_LIB_BASE='http://127.0.0.1:9/lib/'"); pg2 = ctx2.new_page(); pg2.goto(url); pg2.wait_for_function('!!window.TSL', timeout=20000)
    rg = pg2.evaluate(JS, ['electric guitar', 403, None]); OFF['gtr_dead_src'] = (rg['info'].get('instReq') or {}).get('src'); OFF['gtr_dead_ms'] = rg['info']['ms']
    r = pg2.evaluate(JS, ['dark piano', 403, None]); OFF['dead'] = r['info']['lib']; OFF['dead_inst'] = r['info']['rtys']; OFF['dead_ms'] = r['info']['ms']; OFF['dead_len'] = len(base64.b64decode(r['b64']))
    STOP = True; b.close()
def ff_loud(path):
    t = subprocess.run(['ffmpeg', '-nostats', '-i', path, '-af', 'ebur128=peak=true', '-f', 'null', '-'], capture_output=True, text=True).stderr
    return float(re.findall(r'I:\s+(-?[\d.]+) LUFS', t)[-1]), float(re.findall(r'Peak:\s+(-?[\d.]+) dBFS', t)[-1])
def finger(m, sr):
    n = 4096; fr = np.fft.rfftfreq(n, 1 / sr); ch = np.zeros(12); lm = np.zeros(24); env = []
    for i in range(0, len(m) - n, n // 2):
        S = np.abs(np.fft.rfft(m[i:i + n] * np.hanning(n))); env.append(S[(fr > 2000)].sum())
        k = (fr > 80) & (fr < 2000); ch += np.bincount((np.round(12 * np.log2(fr[k] / 261.63)) % 12).astype(int), weights=S[k], minlength=12)
        e = np.logspace(1.3, 4.3, 25); lm += np.array([S[(fr >= e[j]) & (fr < e[j + 1])].sum() for j in range(24)])
    env = np.diff(np.array(env)); env[env < 0] = 0; return ch / ch.sum(), np.log(lm / lm.sum() + 1e-9), env
smp_ix = json.load(open(os.path.join(ROOT, 'smp', 'index.json'))); feat = {it['f']: it for c, v in smp_ix.items() if c != '_credits' for it in v}; roleOf = {it['f']: c for c, v in smp_ix.items() if c != '_credits' for it in v}
rm = {}
for f_, c_ in roleOf.items():
    if feat[f_].get('ct') and c_ in ('hat', 'ohat', 'crash', 'snare', 'clap', 'perc'): rm.setdefault(c_, []).append(np.log2(feat[f_]['ct']))
rm = {k: float(np.mean(v)) for k, v in rm.items()}
bass_rows = []; ok = True; fps = {}; times = []; bufs = []; lufss = []; durs = []; elems = {}; nbell = 0; nok_gen = 0; ntot = 0; pks = []
for pr, seed, name in RUNS:
    path = f'{OUT}/{name}.wav'; x, sr = sf.read(path); m = x.mean(1); I, tp = ff_loud(path); inf = res[name]; chk = CHK[name]
    pk = 20 * np.log10(np.abs(x).max()); clip = int((np.abs(x) >= .999).sum()); sil = np.abs(x).max() < 1e-3; secs = []
    for s_ in inf['secs']:
        seg = x[int(s_['t0'] * sr):int(s_['t1'] * sr)]; sf.write(f'{OUT}/_seg.wav', seg, sr); secs.append((s_['name'], ff_loud(f'{OUT}/_seg.wav')[0]))
    hook = np.mean([l for n, l in secs if n == 'hook']); low = np.mean([l for n, l in secs if n in ('intro', 'verse', 'break', 'outro')])
    allgen = all(v['gen'] and not v['fmt'] and not v['vox'] for v in chk.values()); ntot += len(chk); nok_gen += sum(1 for v in chk.values() if v['gen'] and not v['fmt'] and not v['vox']); nbell += int(inf['genome']['bell']); bellhit = any(v['toy'] for v in chk.values())
    ir = inf.get('instReq') or {}; amb_ = bool(ir.get('amb')); rq = ir.get('roles') or {}; ig = ir.get('got') or {}; inst_ok = all(str(ig.get(k) or '').startswith('ik_') for k in ('lead', 'hook', 'brk') if rq.get('L')) and (not rq.get('A') or str(ig.get('arp')).startswith('ik_'))
    SMPK = ('agtr', 'ngtr', 'egtr', 'dgtr', 'dkey', 'rhod', 'pnet', 'cp80', 'synk'); isrc = (ir.get('src') or {}); inst_ok = inst_ok and (rq.get('L') not in SMPK or (isrc.get('lead') == 'sample' and isrc.get('hook') == 'sample'))   # v15: названный инструмент играет сэмплом lib, а не синтез-заменой
    if not inst_ok: print('FAIL инструмент', name, rq, ig)
    good = (not sil) and clip == 0 and tp <= -0.5 and (-14.5 if amb_ else -12.5) <= I <= (-11 if amb_ else -8.5) and 55 <= len(x) / sr <= 150 and hook > low and (1 if amb_ else 35) <= inf['nBuf'] <= 75 and inst_ok and (inf['ms'] <= 10000 or name == RUNS[0][2]) and inf['nLayers'] <= 14 and allgen and (not bellhit or inf['genome']['bell'])
    bs_ = inf['bass']; bh = bs_['on'].get('hook', 0); bv = bs_['on'].get('verse', 0); minH = 2.0 if (bs_['style'] == 'sub' or inf['pid'] == 'ambient') else 3.0
    bgood = bh >= minH and bs_['pit4'] >= 3 and bs_['ent'] >= 1.5; bass_rows.append((name, bs_)); ok &= bgood
    if not bgood: print('FAIL бас', name, bs_)
    sem_ = inf.get('sem') or {}
    ok &= good; fps[name] = finger(m, sr); times.append(inf['ms'] / 1000); bufs.append(inf['nBuf']); lufss.append(I); durs.append(len(x) / sr); pks.append(tp)
    sc = [np.log2(feat[f]['ct']) - rm[roleOf[f]] for f in inf['samples'] if roleOf.get(f) in ('hat', 'ohat', 'crash', 'snare', 'clap', 'perc') and feat.get(f, {}).get('ct')]; elems[name] = (sc, [v['br'] for k, v in chk.items() if k in ('lead', 'counter', 'arp', 'stab')])
    print(('OK  ' if good else 'FAIL'), name, '| bpm', inf['bpm'], inf['key'], '| геном:', ' '.join(f'{k}{int(100*w)}' for k, w in inf['genome']['bl']), '| лад', len(inf['genome']['scale']), 'нот ' + ('заимств.' if inf['genome']['bor'] else ''), '| инстр', '/'.join(v['root'] for k, v in chk.items()), '| слоёв', inf['nLayers'], '| ремонт', len(inf['genome']['rep']), '| md', inf['genome']['md'], 'try', inf['genome']['tr'])
    print(f'     длит {len(x)/sr:.1f} с, пик {pk:.2f}, ист.пик {tp:.1f}, LUFS {I:.1f}, клипов {clip}, сборка {inf["ms"]/1000:.1f} с, сэмплов {inf["nBuf"]} | хук {hook:.1f} / прочее {low:.1f}')
names = list(fps); prs = []
for i in range(len(names)):
    for j in range(i + 1, len(names)):
        a, c = fps[names[i]], fps[names[j]]; n = min(len(a[2]), len(c[2])); cor = np.corrcoef(a[2][:n], c[2][:n])[0, 1]; dch = np.abs(a[0] - c[0]).sum(); dsp = np.abs(a[1] - c[1]).mean(); prs.append((dch + dsp, names[i], names[j], dch, dsp, cor))
        if cor > .6 and dch < .2 and dsp < .3 and names[i].split('_')[-1] != names[j].split('_')[-1]: print('  ^ слишком похожи', names[i], names[j]); ok = False
prs.sort(); print('\nразличия между треками (хрома / спектр / корреляция онсетов), 5 самых близких пар из', len(prs), ':')
for _, a, c, dch, dsp, cor in prs[:5]: print(f'  {a:22s} {c:22s} хрома {dch:.2f} спектр {dsp:.2f} онсеты {cor:.2f}')
print(f'  среднее: хрома {np.mean([q[3] for q in prs]):.2f}, спектр {np.mean([q[4] for q in prs]):.2f}, макс. корреляция онсетов {max(q[5] for q in prs):.2f}')
print(f'\nтреков {len(RUNS)}; сборка: среднее {np.mean(times):.1f} с, макс {max(times):.1f} с; длительность {min(durs):.0f}..{max(durs):.0f} с; LUFS {min(lufss):.1f}..{max(lufss):.1f}; ист.пик макс {max(pks):.1f}; сэмплов на трек {np.mean(bufs):.0f}')
print(f'память: куча JS макс {MEM["heap"]:.0f} МБ, RSS chrome макс {MEM["rss"]:.0f} МБ, кэш буферов макс {MEM["cacheN"]} шт / {MEM["cache"]:.1f} МБ')
print(f'тембры собраны геномом: {nok_gen}/{ntot} (готовый пресет без изменений не звучит ни в одном треке); колокольный характер (bellOK) у {nbell} из {len(RUNS)} ({100*nbell/len(RUNS):.0f}%)')
ok &= nok_gen == ntot and nbell <= .1 * len(RUNS) + 1
gib = float(np.mean([e for _, ib in elems.values() for e in ib])); elems = {k: (sc, [e - gib for e in ib]) for k, (sc, ib) in elems.items()}
rng = np.random.default_rng(1); pool_s = [e for sc, _ in elems.values() for e in sc]; pool_i = [e for _, ib in elems.values() for e in ib]
mine = np.mean([np.std(sc + ib) if len(sc + ib) > 1 else 0 for sc, ib in elems.values()]); ctrl = np.mean([np.std(list(rng.choice(pool_s, size=len(sc))) + list(rng.choice(pool_i, size=len(ib)))) for _ in range(200) for sc, ib in elems.values()])
print(f'согласованность: разброс яркости элементов трека (окт.) {mine:.2f} против {ctrl:.2f} у случайной сборки; слоёв макс {max(res[n]["nLayers"] for n in names)}; акцентов у {sum(1 for n in names if res[n]["accent"])}')
ok &= mine < ctrl
print('\nбас (v9): онсетов на такт хук/куплет/брейк, разных высот на 4 такта, доля глайдов, энтропия шагов, гарм. 100–400 к саб (цель, дБ):')
for n_, b_ in bass_rows: print(f"  {n_[:34]:34s} {b_['style']:6s} {b_['on'].get('hook',0):4.1f}/{b_['on'].get('verse',0):4.1f}/{b_['on'].get('break',0):4.1f}  pit4 {b_['pit4']:.1f}  gl {b_['glide']:.2f}  ent {b_['ent']:.2f}  harm {b_.get('harmDb')}")
print(f"  среднее: хук {np.mean([b['on'].get('hook',0) for _, b in bass_rows]):.1f}, куплет {np.mean([b['on'].get('verse',0) for _, b in bass_rows]):.1f}, pit4 {np.mean([b['pit4'] for _, b in bass_rows]):.1f}, глайды {np.mean([b['glide'] for _, b in bass_rows]):.2f}")
print('кэш Cache API (сеть lib оборвана): lib', OFF['cached'], '| из кэша', OFF['cached_hit']); print('гитара при мёртвом lib: src', OFF['gtr_dead_src'], '| сборка', OFF['gtr_dead_ms'] / 1000, 'с'); ok &= bool(OFF['gtr_dead_src']) and all(v in ('fb', 'synth', None) for v in OFF['gtr_dead_src'].values())
print('мёртвый адрес lib + пустой кэш: тембры', OFF['dead_inst'], '| сборка', OFF['dead_ms'] / 1000, 'с | wav байт', OFF['dead_len'])
ok &= bool(OFF['cached']) and OFF['cached_hit'] > 0 and not (OFF['dead'] and OFF['dead']['inst']) and OFF['dead_len'] > 1e6
print('\nИТОГ:', 'всё в норме' if ok else 'есть замечания'); os.remove(f'{OUT}/_seg.wav'); sys.exit(0 if ok else 1)
