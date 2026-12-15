#!/usr/bin/env python3
"""Проверка режима «Только банк» (v31): python3 tools/test_ubonly.py OUT_DIR [--bank bank.zip] [--seeds 1,2,3,4,5,6] [--prompts "trap|lofi chill|free"] [--mp3 DIR] [--quick]
(а) off/mix побитово = git HEAD (с банком и без); (б) only: клипы/TP/LUFS/хук>остальное/время/сеть; (в) разнообразие: only vs mix vs без банка;
(г) точность высоты нот сэмплера независимым pyin по рендеру; (д) fallback: нет банка, крошечный банк (синтетика). Банк и аудио в репо не кладём (--bank — приватный файл)."""
import sys, os, json, base64, re, subprocess, threading, http.server, functools, tempfile, shutil, io, wave, time
import numpy as np
from playwright.sync_api import sync_playwright
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..', 'app')
a = sys.argv[1:]; OUT = a[0] if a else '/tmp/ubonly_out'; os.makedirs(OUT, exist_ok=True)
def opt(n, d=None): return a[a.index(n) + 1] if n in a else d
BANK = opt('--bank', '/tmp/userbank/bank.zip'); SEEDS = [int(x) for x in opt('--seeds', '1,2,3,4,5,6').split(',')]; PROMPTS = opt('--prompts', 'trap|lofi chill|free').split('|'); MP3 = opt('--mp3'); QUICK = '--quick' in a
def serve(d):
    class Q(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *x, **k): pass
    s = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=d)); threading.Thread(target=s.serve_forever, daemon=True).start(); return s
S1 = serve(ROOT); U1 = f'http://127.0.0.1:{S1.server_port}/index.html'
OLD = tempfile.mkdtemp()
for n in os.listdir(ROOT):
    if n != 'index.html': os.symlink(os.path.abspath(os.path.join(ROOT, n)), os.path.join(OLD, n))
open(os.path.join(OLD, 'index.html'), 'wb').write(subprocess.run(['git', '-C', HERE, 'show', 'HEAD:app/index.html'], capture_output=True, check=True).stdout)
S2 = serve(OLD); U2 = f'http://127.0.0.1:{S2.server_port}/index.html'
JS = """async([pr,seed,ub,ubm,keep])=>{TSL.lastOnly=null;const r=await TSL.generate(pr,{seed,noStore:true,ub,ubm,keepStems:keep});const b=TSL.wavBlob(r.L,r.R),u=new Uint8Array(await b.arrayBuffer());let s='';for(let i=0;i<u.length;i+=32768)s+=String.fromCharCode.apply(null,u.subarray(i,i+32768));
 const ev=TSL.lastEvents;return{info:r.info,b64:btoa(s),secs:ev?ev.sections:[],only:TSL.lastOnly}}"""
def wav(b64):
    w = wave.open(io.BytesIO(base64.b64decode(b64))); n = w.getnframes(); x = np.frombuffer(w.readframes(n), '<i2').astype('f4').reshape(-1, w.getnchannels()) / 32768; return x, w.getframerate()
def loud(path):
    t = subprocess.run(['ffmpeg', '-nostats', '-i', path, '-af', 'ebur128=peak=true', '-f', 'null', '-'], capture_output=True, text=True).stderr
    return float(re.findall(r'I:\s+(-?[\d.]+) LUFS', t)[-1]), float(re.findall(r'Peak:\s+(-?[\d.]+) dBFS', t)[-1])
def feat(x, sr):
    m = x.mean(1); n = 4096; fr = np.fft.rfftfreq(n, 1 / sr); S = []
    for i in range(0, len(m) - n, n * 2): S.append(np.abs(np.fft.rfft(m[i:i + n] * np.hanning(n))) ** 2)
    S = np.mean(S, 0); cen = float((S * fr).sum() / S.sum()); e = np.logspace(1.5, 4.3, 17); lm = np.array([S[(fr >= e[j]) & (fr < e[j + 1])].sum() for j in range(16)]); lm = np.log(lm / lm.sum() + 1e-9)
    cs = []
    for i in range(0, len(m) - n, n * 4):
        s = np.abs(np.fft.rfft(m[i:i + n] * np.hanning(n))) ** 2; cs.append((s * fr).sum() / (s.sum() + 1e-12))
    return cen, lm, float(np.std(cs))
def hook_gt_rest(x, sr, secs):
    m = x.mean(1); fr = int(sr * .4); r = lambda a, b: float(np.sqrt(np.mean(m[int(a * sr):int(b * sr)] ** 2)) + 1e-9)
    h = [r(s['t0'], s['t1']) for s in secs if s['name'] == 'hook' and s['t1'] - s['t0'] > 1]; o = [r(s['t0'], s['t1']) for s in secs if s['name'] in ('verse', 'break') and s['t1'] - s['t0'] > 1]
    return bool(h and o and np.mean(h) > np.mean(o)), (20 * np.log10(np.mean(h) / np.mean(o)) if h and o else None)
def comb_err(y, m, sr=44100):   # гребёнка гармоник: лучшая основная в ±600 цент от цели (без субгармоник pyin) → ошибка в центах
    n = 16384; w = y[:n] * np.hanning(min(n, len(y))) if len(y) >= n else np.pad(y, (0, n - len(y))) * np.hanning(n); X = np.abs(np.fft.rfft(w, n)); fr = np.fft.rfftfreq(n, 1 / sr); tgt = 440 * 2 ** ((m - 69) / 12)
    cs = np.arange(-600, 601, 3); best = None; sal = []
    for c in cs:
        f = tgt * 2 ** (c / 1200); sal.append(sum(np.interp(f * h, fr, X) * (1 / h ** .5) for h in range(1, 9) if f * h < sr / 2.2))
    sal = np.array(sal); k = int(np.argmax(sal)); return float(abs(cs[k]))
def pitch_ok(only, sr=44100):
    import librosa; py = []; cb = []
    for q in only or []:
        y = np.frombuffer(base64.b64decode(q['b64']), '<i2').astype('f4') / 8000; y = y[int(.04 * sr):]
        f0, vf, _ = librosa.pyin(y, fmin=60, fmax=2000, sr=sr, frame_length=2048); f = f0[~np.isnan(f0)]; tgt = 440 * 2 ** ((q['m'] - 69) / 12)
        if len(f) >= 3: py.append(abs(1200 * np.log2(np.median(f) / tgt)))
        cb.append(comb_err(y, q['m']))
    return py, cb
ok = True; R = {}
def check(name, cond, extra=''):
    global ok; ok &= bool(cond); print(('OK   ' if cond else 'FAIL ') + name, extra); R[name] = bool(cond)
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox'])
    def newpage(url, bank=None):
        c = b.new_context(); c.add_init_script(f"window.TS_LIB_BASE='{url.rsplit('/', 1)[0]}/lib/'"); pg = c.new_page(); pg.on('pageerror', lambda e: print('PAGE ERROR', str(e)[:200])); pg.goto(url); pg.wait_for_function('!!window.TSL', timeout=30000)
        if bank: pg.set_input_files('#ubFile', bank); pg.wait_for_function("document.querySelector('#ubSt').textContent.includes('Импортировано')", timeout=180000)
        return pg
    combos = [(pr, sd) for pr in PROMPTS for sd in SEEDS]; bit = combos[::3][:4] if not QUICK else combos[:2]
    # (а) off/mix побитово = HEAD: без банка и с банком
    for lab, bk in (('без банка', None), ('с банком', BANK)):
        pn, po = newpage(U1, bk), newpage(U2, bk)
        for mode in ('off', 'mix'):
            same = 0
            for pr, sd in bit:
                kw = (mode != 'off', mode)
                rn = pn.evaluate(JS, [pr, sd, kw[0], kw[1], False]); ro = po.evaluate(JS, [pr, sd, kw[0], kw[1], False]); same += rn['b64'] == ro['b64']
            check(f'(а) {mode} {lab} побитово = HEAD', same == len(bit), f'{same}/{len(bit)}')
        if bk is None:   # only без банка → откат в off, побитово равен off
            pr, sd = bit[0]; r1 = pn.evaluate(JS, [pr, sd, True, 'only', False]); r0 = pn.evaluate(JS, [pr, sd, False, 'off', False]); u = r1['info'].get('ub') or {}
            check('(д) only без банка: mode=mix(fallback), причина, звук = off', u.get('mode') == 'mix(fallback)' and (u.get('only') or {}).get('fallback') and r1['b64'] == r0['b64'], str((u.get('only') or {}).get('fallback')))
        pn.context.close(); po.context.close()
    # (д) крошечный синтетический банк → fallback
    d = tempfile.mkdtemp(); subprocess.run([sys.executable, os.path.join(HERE, 'ub_synth_bank.py'), d, '2', '2'], check=True, capture_output=True)
    pt = newpage(U1, os.path.join(d, 'bank.zip')); r = pt.evaluate(JS, [PROMPTS[0], SEEDS[0], True, 'only', False]); u = r['info'].get('ub') or {}
    check('(д) крошечный банк: mode=mix(fallback)', u.get('mode') == 'mix(fallback)', str((u.get('only') or {}).get('fallback'))); print('  строка:', r['info']['line'][-110:]); pt.context.close()
    # (б,в,г) реальный банк
    pb = newpage(U1, BANK); pn = newpage(U1); nreq = []
    pb.on('request', lambda rq: nreq.append(rq.url) if not rq.url.startswith(('http://127.0.0.1', 'data:', 'blob:')) else None)
    rows = []; F = {'only': {}, 'mix': {}, 'none': {}}; aud_all = []; comb_all = []
    for pr, sd in combos:
        name = f'{pr.replace(" ", "-")}_{sd}'; row = dict(name=name)
        for mode in ('only', 'mix'):
            r = pb.evaluate(JS, [pr, sd, True, mode, mode == 'only']); x, sr = wav(r['b64']); path = f'{OUT}/{name}_{mode}.wav'; open(path, 'wb').write(base64.b64decode(r['b64']))
            lu, tp = loud(path); cen, lm, sp = feat(x, sr); h, hd = hook_gt_rest(x, sr, r['secs']); F[mode][(pr, sd)] = (cen, lm, sp)
            row[mode] = dict(ms=r['info']['ms'], lufs=lu, tp=tp, clip=int((np.abs(x) > .999).sum()), nan=int(np.isnan(x).sum()), cen=int(cen), hook_gt=h, hook_db=None if hd is None else round(hd, 1))
            if mode == 'only':
                ub = r['info'].get('ub') or {}; row['mode'] = ub.get('mode'); row['ob'] = ub.get('only') or {}; pe, cbe = pitch_ok(r['only']); aud_all += pe; comb_all += cbe
                row['pyin_ok50'] = round(float(np.mean([c <= 50 for c in pe])), 3) if pe else None; row['comb_ok50'] = round(float(np.mean([c <= 50 for c in cbe])), 3) if cbe else None
                if MP3 and pr == PROMPTS[0]: os.makedirs(MP3, exist_ok=True); subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', '20', '-t', '30', '-i', path, '-b:a', '192k', f'{MP3}/s{sd}.mp3'])
            elif MP3 and sd in (1, 2) and pr == PROMPTS[0]: subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', '20', '-t', '30', '-i', path, '-b:a', '192k', f'{MP3}/s{sd}_mix.mp3'])
            os.remove(path)
        r = pn.evaluate(JS, [pr, sd, True, 'mix', False]); x, sr = wav(r['b64']); F['none'][(pr, sd)] = feat(x, sr); row['none'] = dict(ms=r['info']['ms'], cen=int(F['none'][(pr, sd)][0]))
        rows.append(row); ob = row['ob']; print(name, row['mode'], 'segs', ob.get('segs'), 'zones', ob.get('zones'), 'played', ob.get('played'), 'pitchErr', ob.get('pitchErr'), 'pyin', row['pyin_ok50'], 'comb', row['comb_ok50'], '| LUFS %.1f TP %.1f clip %d hook>rest %s | ms only %d mix %d none %d' % (row['only']['lufs'], row['only']['tp'], row['only']['clip'], row['only']['hook_gt'], row['only']['ms'], row['mix']['ms'], row['none']['ms']), flush=True)
    json.dump(rows, open(f'{OUT}/rows.json', 'w'), ensure_ascii=False, default=str)
    check('(б) only включился во всех', all(r['mode'] == 'only' for r in rows), str([r['name'] for r in rows if r['mode'] != 'only']))
    check('(б) клипов 0, NaN 0', all(r['only']['clip'] == 0 and r['only']['nan'] == 0 for r in rows))
    check('(б) TP <= -1', all(r['only']['tp'] <= -1.0 for r in rows), f"макс {max(r['only']['tp'] for r in rows):.2f}")
    check('(б) LUFS как у mix (±0.4) и в -12..-9 (цель движка -10.5, у «тяжёлых»/soft -11.5)', all(abs(r['only']['lufs'] - r['mix']['lufs']) <= .4 and -12 <= r['only']['lufs'] <= -9 for r in rows), f"only {min(r['only']['lufs'] for r in rows):.1f}..{max(r['only']['lufs'] for r in rows):.1f}, разность с mix макс {max(abs(r['only']['lufs'] - r['mix']['lufs']) for r in rows):.2f}")
    check('(б) хук > остальное', all(r['only']['hook_gt'] for r in rows), str([r['name'] for r in rows if not r['only']['hook_gt']]))
    dt = [r['only']['ms'] - r['mix']['ms'] for r in rows]; check('(б) сборка only <= mix + 4 с (среднее)', np.mean(dt) <= 4000, f'среднее {np.mean(dt):.0f} мс, макс {max(dt)}')
    check('(б) запросов в сеть нет', not nreq, str(nreq[:3]))
    # (в) разнообразие между сидами одного промпта
    def div(k):
        d = []; cs = []
        for pr in PROMPTS:
            ks = [(pr, sd) for sd in SEEDS]
            for i in range(len(ks)):
                for j in range(i + 1, len(ks)): d.append(float(np.sqrt(np.mean((F[k][ks[i]][1] - F[k][ks[j]][1]) ** 2))))
        allc = [F[k][c][0] for c in combos]; sd_ = [F[k][c][2] for c in combos]
        return float(np.mean(d)), float(np.std(np.log(allc))), float(np.mean(sd_))
    for k in ('none', 'mix', 'only'): v = div(k); R['div_' + k] = v; print(f'(в) {k}: лог-спектральная дистанция между сидами {v[0]:.3f}, разброс центроида (лог-std) {v[1]:.3f}, разброс центроида внутри трека {v[2]:.0f} Гц')
    check('(в) only разнообразнее mix по дистанции между сидами', R['div_only'][0] > R['div_mix'][0], f"{R['div_only'][0]:.3f} vs {R['div_mix'][0]:.3f}")
    # (г) высота
    pe = np.array(aud_all); pp = [r['ob'].get('pitchErr') or {} for r in rows if r['mode'] == 'only']; ok_in = [p_['ok50'] for p_ in pp if p_.get('ok50') is not None]
    cb = np.array(comb_all); print(f'(г) YIN в движке: доля нот лида ≤50 цент {np.mean(ok_in):.3f}; независимо по рендеру: гребёнка гармоник n={len(cb)} ≤50 цент {np.mean(cb <= 50):.3f}, медиана {np.median(cb):.0f}; pyin (чувствителен к субгармоникам) ≤50 цент {np.mean(pe <= 50):.3f}, медиана {np.median(pe):.0f}')
    rows_ = [r for r in rows if r['mode'] == 'only']; cov = [r['ob'].get('cov') for r in rows_] or [0]; sm = [r['ob'].get('shiftMed') for r in rows_] or [0]; p90 = [r['ob'].get('shiftP90') for r in rows_] or [0]; print(f'(г) покрытие лида зонами ±4: мин {min(cov):.2f}; сдвиг высоты медиана {np.mean(sm):.2f}, p90 {np.mean(p90):.2f} п/т; октавных переносов: {sum((r["ob"]["played"] or {}).get("oct", 0) for r in rows_)}; пропущено нот: {sum((r["ob"]["played"] or {}).get("drop", 0) for r in rows_)} из {sum(sum((r["ob"]["played"] or {}).get(k, 0) for k in "LCASP") + (r["ob"]["played"] or {}).get("drop", 0) for r in rows_)}')
    check('(г) независимая оценка (гребёнка): >= 90% нот в допуске 50 цент', np.mean(cb <= 50) >= .9, f'{np.mean(cb <= 50):.3f}')
    print('сегментов/зон на трек (среднее):', int(np.mean([r['ob']['segs'] for r in rows])), int(np.mean([r['ob']['zones'] for r in rows])), '| центроид only/mix/без банка:', int(np.mean([r['only']['cen'] for r in rows])), int(np.mean([r['mix']['cen'] for r in rows])), int(np.mean([r['none']['cen'] for r in rows])))
json.dump(R, open(f'{OUT}/summary.json', 'w'), default=str); shutil.rmtree(OLD, ignore_errors=True); print('ИТОГО:', 'OK' if ok else 'есть замечания'); sys.exit(0 if ok else 1)
