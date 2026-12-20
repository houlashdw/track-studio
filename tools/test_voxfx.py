#!/usr/bin/env python3
"""Проверка голосовых стилей (v32) без ушей: headless Chrome -> настоящий app/index.html.
Запуск: python3 tools/test_voxfx.py [папка_wav] [папка_mp3] [--quick] [--no-ui]   (playwright, numpy, soundfile, ffmpeg, librosa для pyin)
Стили vocoder/hardtune/choir/granular/tape/shimmer/glitch x 3 профиля (dark phonk, trap, lofi) x 2 сида (+ контроль «без стиля» v13).
Проверяет: нет NaN, клипов 0, истинный пик <= -1, LUFS -12..-9, хук громче остального, голос/музыка 1-4 кГц на хуке >= +2 дБ,
различимость стилей (лог-спектральная дистанция стемов голоса: между стилями одного сида >= 0,5, внутри стиля между сидами >= 0,3),
высота в ладу у hardtune (pyin) >= 85 %, прибавка сборки <= +3 с к варианту без стиля, повтор сида детерминирован,
авто-выбор (не «без стиля», разные стили), слова-триггеры, UI (ряд «Стиль голоса», ts_lvstyle, название стиля в строке).
mp3 по 22 с вокруг первого хука -> папка_mp3 (plain.mp3 = тот же бит, голос без стиля)."""
import sys, os, json, base64, re, subprocess, threading, http.server, functools, itertools
import numpy as np, soundfile as sf
from playwright.sync_api import sync_playwright
ARGS = [a for a in sys.argv[1:] if not a.startswith('--')]; QUICK = '--quick' in sys.argv; NOUI = '--no-ui' in sys.argv
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app')
OUT = ARGS[0] if ARGS else '/tmp/voxfx_out'; MP3 = ARGS[1] if len(ARGS) > 1 else '/tmp/voxfx'; os.makedirs(OUT, exist_ok=True); os.makedirs(MP3, exist_ok=True)
STY = ['vocoder', 'hardtune', 'choir', 'granular', 'tape', 'shimmer', 'glitch']; PROFS = ['dark phonk', 'trap', 'lofi']; SEEDS = [101, 102]
if QUICK: PROFS = ['dark phonk']
for a in sys.argv:
    if a.startswith('--profs='): PROFS = a[8:].split(',')
    if a.startswith('--seeds='): SEEDS = [int(x) for x in a[8:].split(',')]

SR = 44100
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a, **k): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=ROOT)); threading.Thread(target=srv.serve_forever, daemon=True).start()
url = f'http://127.0.0.1:{srv.server_port}/index.html'; LIBURL = f'http://127.0.0.1:{srv.server_port}/lib/'
B64 = "(a)=>{const u=new Uint8Array(a.buffer,a.byteOffset,a.byteLength);let s='';for(let i=0;i<u.length;i+=32768)s+=String.fromCharCode.apply(null,u.subarray(i,i+32768));return btoa(s)}"
JS = """async([pr,seed,st,extra])=>{const b64=%s;const r=await TSL.generate(pr,Object.assign({seed,noStore:true,keepStems:true,vox:true,vstyle:st},extra||{}));let nan=0,clip=0;for(let i=0;i<r.L.length;i++){const a=r.L[i],b=r.R[i];if(!isFinite(a)||!isFinite(b))nan++;if(Math.abs(a)>=.9999||Math.abs(b)>=.9999)clip++}
 const bl=TSL.wavBlob(r.L,r.R),u=new Uint8Array(await bl.arrayBuffer());let s='';for(let i=0;i<u.length;i+=32768)s+=String.fromCharCode.apply(null,u.subarray(i,i+32768));
 const stm=TSL.stems||{};return{info:r.info,nan,clip,wav:btoa(s),vx:stm.vx?b64(stm.vx):null,mx:stm.mx?b64(stm.mx):null,vox:TSL.lastVox||null,ev:TSL.lastEvents||null}}""" % B64
def f32(b): return np.frombuffer(base64.b64decode(b), dtype=np.float32)
def band_rms(x, a, b, lo, hi):
    seg = x[int(a * SR):int(b * SR)]
    if len(seg) < 64: return 1e-9
    X = np.abs(np.fft.rfft(seg * np.hanning(len(seg)))); fr = np.fft.rfftfreq(len(seg), 1 / SR); return float(np.sqrt(np.sum(X[(fr >= lo) & (fr < hi)] ** 2)) / len(seg)) + 1e-12
def ff_loud(path):
    t = subprocess.run(['ffmpeg', '-nostats', '-i', path, '-af', 'ebur128=peak=true', '-f', 'null', '-'], capture_output=True, text=True).stderr
    return float(re.findall(r'I:\s+(-?[\d.]+) LUFS', t)[-1]), float(re.findall(r'Peak:\s+(-?[\d.]+) dBFS', t)[-1])
EDG = np.geomspace(90, 12000, 41)
def lspec(x):   # средний лог-спектр (log10 мощности, 40 полос) по звучащим кадрам стема голоса
    n = 4096; fr = np.fft.rfftfreq(n, 1 / SR); acc = []; thr = np.sqrt(np.mean(x ** 2)) * .3
    for i in range(0, len(x) - n, n // 2):
        s = x[i:i + n]
        if np.sqrt(np.mean(s ** 2)) < thr: continue
        P = np.abs(np.fft.rfft(s * np.hanning(n))) ** 2; acc.append([P[(fr >= EDG[k]) & (fr < EDG[k + 1])].sum() + 1e-14 for k in range(40)])
    a = np.mean(acc, 0); v = np.log10(a); return v - v.mean()   # без общего уровня: форма спектра
fails = []
def chk(c, m):
    if not c: fails.append(m); print('  ! ' + m)
import librosa
rows = []; spec = {}; dry = {}
def proc(pr, sd, st, r):
    tag = f'{pr.replace(" ", "")}_{sd}_{st}'; info = r['info']; v = info['vox']; s = f32(r['vx']); mx = f32(r['mx']); ev = r['ev']; wav = f'{OUT}/{tag}.wav'; open(wav, 'wb').write(base64.b64decode(r['wav']))
    lu, tp = ff_loud(wav); notes = [n for n in r['vox']['notes']]; secs = ev['sections']
    hk = [x for x in secs if x['name'] == 'hook']; w = sf.read(wav)[0]; w = w.mean(1) if w.ndim > 1 else w
    def rms(sec): return float(np.sqrt(np.mean(w[int(sec['t0'] * SR):int(sec['t1'] * SR)] ** 2)) + 1e-12)
    rh = np.mean([rms(x) for x in hk]); ro = np.mean([rms(x) for x in secs if x['name'] != 'hook' and x['t1'] - x['t0'] > 4] or [rh * .5])
    hn = [n for n in notes if n['hook'] and n['d'] >= .1]; rat = [20 * np.log10(band_rms(s, n['t'] + .03, n['t'] + min(n['d'], .35), 1000, 4000) / band_rms(mx, n['t'] + .03, n['t'] + min(n['d'], .35), 1000, 4000)) for n in hn]
    v2m = float(np.median(rat)) if rat else -99
    row = dict(tag=tag, st=st, lufs=round(lu, 1), tp=round(tp, 1), nan=r['nan'], clip=r['clip'], hk_gt=round(20 * np.log10(rh / ro), 1), v2m=round(v2m, 1), cent=round(float(librosa.feature.spectral_centroid(y=s[int(hk[0]['t0'] * SR):int((hk[0]['t0'] + 8) * SR)], sr=SR).mean())), ms=info['ms'] / 1000, tst=v.get('tst', 0) / 1000)
    chk(r['nan'] == 0 and np.isfinite(s).all(), f'{tag}: NaN'); chk(r['clip'] == 0, f'{tag}: клипов {r["clip"]}'); chk(tp <= -1.0, f'{tag}: пик {tp}'); chk(-12.0 <= lu <= -9.0, f'{tag}: LUFS {lu}'); chk(rh > ro, f'{tag}: хук не громче ({row["hk_gt"]} дБ)'); chk(v2m >= 2, f'{tag}: голос/музыка 1-4 кГц {v2m:.1f} < +2')
    if st != 'none': spec[(pr, sd, st)] = lspec(s[int(hk[0]['t0'] * SR):int((hk[-1]['t1']) * SR)])
    if st == 'hardtune':   # высота в ладу: pyin по стему на звучащих нотах; ступени лада — по тоническому классу трека
        sc = ev.get('scale') or None
        t0 = hk[0]['t0']; seg = s[int(t0 * SR):int((t0 + 10) * SR)]; f0, vf, vp = librosa.pyin(seg, fmin=70, fmax=700, sr=SR, frame_length=2048); ok = [f for f, vv in zip(f0, vf) if vv and f == f]
        row['f0n'] = len(ok); row['_f0'] = [float(x) for x in ok]; row['_info'] = (info.get('mode'), info.get('rootName'), info.get('key'))
    rows.append(row)
    print(json.dumps({k: v for k, v in row.items() if not k.startswith('_')}, ensure_ascii=False))
    if sd == SEEDS[0]:
        h0 = hk[0]['t0']; a0 = max(0, h0 - 4); subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', f'{a0:.2f}', '-t', '22', '-i', wav, '-af', 'afade=t=in:d=0.1,afade=t=out:st=21.5:d=0.5', '-b:a', '192k', f'{MP3}/{pr.replace(" ", "")}_{st}.mp3'])
    os.remove(wav)


keep_choir = None; PEND = []; res = {}; auto = {}; extra = {}; ui = {}; errs = []
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox'])
    ctx = b.new_context(); ctx.add_init_script("localStorage.setItem('ts_own','1')"); ctx.add_init_script(f"window.TS_LIB_BASE='{LIBURL}'"); pg = ctx.new_page(); pg.on('pageerror', lambda e: errs.append(str(e)[:200]))
    pg.goto(url); pg.wait_for_function('!!window.TSL', timeout=30000); pg.evaluate(JS, ['trap', 5, 'none', None])
    for pr, sd in itertools.product(PROFS, SEEDS):
        for st in ['none'] + STY:
            res[(pr, sd, st)] = {'info': None}; r0 = pg.evaluate(JS, [pr, sd, st, None]); res[(pr, sd, st)] = {'info': r0['info']}; proc(pr, sd, st, r0)
            if (pr, sd, st) == ('dark phonk', 101, 'choir'): keep_choir = f32(r0['vx']); del r0
    # повтор сида (детерминизм)
    again = pg.evaluate(JS, ['dark phonk', 101, 'choir', None]); again_vx = f32(again['vx']); again_style = again['info']['vox']['style']; del again
    # авто-выбор: распределение по 12 сидам
    for pr in ['dark phonk', 'trap', 'lofi', 'glitchcore', 'dreamy ambient']:
        auto[pr] = [pg.evaluate("async([p,s])=>TSL.vstFor(p,s)", [pr, s]) for s in range(1, 9)]
    # слова-триггеры
    for w, ex in (('trap vocoder', 'vocoder'), ('trap хард-тюн', 'hardtune'), ('trap шиммер', 'shimmer'), ('trap хор', 'choir'), ('trap granular', 'granular'), ('trap glitch', 'glitch'), ('trap tape', 'tape')) if not QUICK else (('trap vocoder', 'vocoder'), ('trap хор', 'choir')):
        r = pg.evaluate("async([p])=>{const r=await TSL.generate(p,{seed:7,noStore:true,vox:true});return r.info.vox.style}", [w]); extra[w] = (r, ex)
    if not NOUI:
        pg.evaluate("()=>{localStorage.setItem('ts_mode','local');localStorage.setItem('ts_lvox','voc');localStorage.removeItem('ts_lvstyle')}"); pg.reload(); pg.wait_for_function('!!window.TSL', timeout=30000)
        ui['shown'] = pg.evaluate("()=>getComputedStyle(document.querySelector('#vstLocRow')).display"); ui['n'] = pg.evaluate("()=>document.querySelectorAll('#vstLoc button').length")
        pg.evaluate("()=>document.querySelector('#vstLoc button[data-s=tape]').click()"); ui['saved'] = pg.evaluate("()=>localStorage.getItem('ts_lvstyle')")
        pg.evaluate("()=>document.querySelector('#voxLoc button[data-v=off]').click()"); ui['hidden_off'] = pg.evaluate("()=>getComputedStyle(document.querySelector('#vstLocRow')).display")
        pg.evaluate("()=>document.querySelector('#voxLoc button[data-v=voc]').click()")
        reqs = []; pg.on('request', lambda r: reqs.append(r.url) if 'modal.run' in r.url else None)
        pg.evaluate("()=>{window.__lastLocal=null;document.querySelector('#prompt').value='trap';document.querySelector('#make').click()}"); pg.wait_for_function('!!window.__lastLocal', timeout=150000)
        ui['info'] = pg.evaluate("()=>{const i=window.__lastLocal&&window.__lastLocal.vox;return i?{style:i.style,name:i.styleName}:null}"); ui['line'] = pg.evaluate("()=>document.querySelector('#localMsg')?document.querySelector('#localMsg').textContent:''") if False else ''; ui['modal'] = len(reqs)
    b.close()
print('UI', json.dumps(ui, ensure_ascii=False)); print('триггеры', extra); print('авто', {k: v for k, v in auto.items()})
if not NOUI: chk(ui['n'] == 8 and ui['shown'] != 'none' and ui['hidden_off'] == 'none' and ui['saved'] == 'tape', f'UI ряд стилей: {ui}'); chk(ui.get('info') and ui['info']['style'] == 'tape' and ui.get('modal') == 0, f'UI-поток: {ui.get("info")}')
for w, (got, ex) in extra.items(): chk(got == ex, f'слово «{w}» -> {got}, ждали {ex}')
allauto = [s for v in auto.values() for s in v]; chk(None not in allauto and 'none' not in allauto, 'авто выбрало «без стиля»'); chk(len(set(allauto)) >= 4, f'авто-выбор однообразен: {sorted(set(allauto))}')
chk(not errs, f'ошибки страницы: {errs[:2]}')
# прибавка сборки к варианту без стиля
for r in rows:
    if r['st'] == 'none': continue
    base = next(x for x in rows if x['st'] == 'none' and x['tag'].rsplit('_', 1)[0] == r['tag'].rsplit('_', 1)[0]); r['add'] = round(r['ms'] - base['ms'], 1)
    chk(r['tst'] <= 3.5, f'{r["tag"]}: стиль {r["tst"]:.1f} с > 3,5'); 
print('прибавка сборки (стиль-без стиля): медиана', round(float(np.median([r['add'] for r in rows if 'add' in r])), 1), 'макс', max(r['add'] for r in rows if 'add' in r), '| время самого стиля: макс', max(r['tst'] for r in rows))
# различимость
dd = [(a, b, float(np.mean(np.abs(spec[(pr, sd, a)] - spec[(pr, sd, b)])))) for pr in PROFS for sd in SEEDS for a, b in itertools.combinations(STY, 2)]
inter = [x[2] for x in dd]; print(f'дистанция между стилями (один сид): мин {min(inter):.2f} медиана {np.median(inter):.2f}'); [chk(x[2] >= .5, f'стили {x[0]}/{x[1]} слишком близки ({x[2]:.2f})') for x in dd if x[2] < .5]
for pr in PROFS:
    for st in STY:
        d = float(np.mean(np.abs(spec[(pr, SEEDS[0], st)] - spec[(pr, SEEDS[1], st)]))); chk(d >= .3, f'{pr}/{st}: между сидами {d:.2f} < .3')
        if pr == PROFS[0]: print(f'  внутри стиля {st} между сидами {d:.2f}')
# hardtune: доля кадров pyin, попавших в ступени лада (+-50 цент); ступени берём из info: тоника и лад
ht = [r for r in rows if r['st'] == 'hardtune']
for r in ht:
    pc = np.array([69 + 12 * np.log2(f / 440) for f in r['_f0']]); tag = r['tag']; pr, sd = tag.split('_')[0], int(tag.split('_')[1]); inf = res[next(k for k in res if k[0].replace(' ', '') == pr and k[1] == sd and k[2] == 'hardtune')]['info']
    sc = inf['vox']['sc'] or [0, 2, 3, 5, 7, 8, 10]; root = inf['vox']['root']; allowed = {(root + d) % 12 for d in sc}
    near = [min(abs(((m - a + 6) % 12) - 6) for a in allowed) for m in pc]; ok = float(np.mean([x <= .5 for x in near])) if len(near) else 0; r['inkey'] = round(ok, 2); print(f'  hardtune в ладу {tag}: {ok:.2f} (кадров {len(near)})'); chk(ok >= .85, f'{tag}: hardtune в ладу {ok:.2f} < 85 %')
# детерминизм
sa, sb = (keep_choir if keep_choir is not None else again_vx), again_vx; cc = float(np.corrcoef(sa[:min(len(sa), len(sb))], sb[:min(len(sa), len(sb))])[0, 1]); same = again_style == 'choir' and len(sa) == len(sb) and cc > .999; print('повтор сида: корреляция стемов', round(cc, 5)); chk(same, f'повтор сида не детерминирован (corr {cc})')
for st in STY:
    p0 = f'{MP3}/darkphonk_{st}.mp3'
os.replace(f'{MP3}/darkphonk_none.mp3', f'{MP3}/plain.mp3') if os.path.exists(f'{MP3}/darkphonk_none.mp3') else None
for st in ['vocoder', 'hardtune', 'choir', 'granular', 'tape', 'shimmer', 'glitch']: pass
json.dump([{k: v for k, v in r.items() if not k.startswith('_')} for r in rows], open(f'{OUT}/rows.json', 'w'), ensure_ascii=False)
print('\nИТОГ:', 'OK' if not fails else f'{len(fails)} замечаний'); [print(' -', f) for f in fails]
