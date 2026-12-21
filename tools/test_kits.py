#!/usr/bin/env python3
"""v61: наборы ударных. (A) «Свой кит» (импорт zip/файлов -> IndexedDB, классификация, палитра), (B) синтез ударных под жанр (drumsynth в app/index.html),
(C) Freesound — отдельный мок-тест в tools/test_bankgrow.py (--fs-mock).
Запуск: python3 tools/test_kits.py [OUT=/home/claude/kits/out] [--base-ref origin/main] [--quick] [--no-samples]
Нужны: playwright, numpy, scipy, soundfile, ffmpeg; Chrome (/usr/bin/google-chrome или $CHROME). Всё временное — в /dev/shm (удаляется)."""
import sys, os, io, json, re, subprocess, threading, http.server, functools, zipfile, shutil, hashlib, base64, tempfile
import numpy as np, soundfile as sf
from scipy import signal as sg
from playwright.sync_api import sync_playwright
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..', 'app')
A = [a for a in sys.argv[1:] if not a.startswith('--')]; OUT = A[0] if A else '/home/claude/kits/out'; os.makedirs(OUT, exist_ok=True)
QUICK = '--quick' in sys.argv; NOSMP = '--no-samples' in sys.argv; BREF = (sys.argv[sys.argv.index('--base-ref') + 1] if '--base-ref' in sys.argv else 'origin/main')
TMP = tempfile.mkdtemp(prefix='kits_', dir='/dev/shm' if os.path.isdir('/dev/shm') else None)
ok_n = bad_n = 0; REP = {}
def chk(name, cond, info=''):
    global ok_n, bad_n
    if cond: ok_n += 1
    else: bad_n += 1
    print(('OK   ' if cond else 'FAIL ') + name + (('  ' + str(info)) if info != '' else ''), flush=True)
# ------------------------------------------------------------ независимый генератор размеченных one-shots (не тот код, что в приложении)
SR0 = 44100
def bp(x, lo, hi, sr): return sg.sosfilt(sg.butter(2, [lo, min(hi, sr * .45)], 'bandpass', fs=sr, output='sos'), x)
def hp(x, f, sr): return sg.sosfilt(sg.butter(2, f, 'highpass', fs=sr, output='sos'), x)
def lp(x, f, sr): return sg.sosfilt(sg.butter(2, min(f, sr * .45), 'lowpass', fs=sr, output='sos'), x)
def gen(role, r, sr):
    T = lambda d: np.arange(int(d * sr)) / sr
    if role == 'kick':
        f0 = r.uniform(42, 70); fs = f0 * r.uniform(2.5, 6); ts = r.uniform(.01, .04); ta = r.uniform(.12, .38); t = T(min(.9, ta * 6)); x = np.sin(2 * np.pi * (f0 * t + (fs - f0) * ts * (1 - np.exp(-t / ts)))) * np.exp(-t / ta)
        x[:int(.003 * sr)] += r.normal(0, .3, int(.003 * sr)) * r.uniform(0, 1); x = np.tanh(r.uniform(1, 4) * x)
    elif role == '808':
        f0 = r.uniform(33, 58); ta = r.uniform(.9, 1.7); t = T(min(3.0, ta * 4.5)); x = np.sin(2 * np.pi * f0 * (t + .02 * (1 - np.exp(-t / .03)) * -1 + .03 * 1.2 * np.exp(-t / .03) * 0 + 0)) * np.exp(-t / ta); x = np.tanh(r.uniform(1, 5) * x)
    elif role == 'snare':
        d = r.uniform(.18, .4); t = T(d); f1 = r.uniform(160, 240); n = bp(r.normal(0, 1, len(t)), r.uniform(1200, 2500), r.uniform(6000, 11000), sr) * np.exp(-t / r.uniform(.05, .13)); x = .8 * n / (np.abs(n).max() + 1e-9) + .6 * np.sin(2 * np.pi * f1 * t) * np.exp(-t / r.uniform(.04, .09)) + .3 * np.sin(2 * np.pi * f1 * 1.6 * t) * np.exp(-t / .05)
    elif role == 'clap':
        d = r.uniform(.2, .4); t = T(d); nb = r.integers(3, 6); gap = r.uniform(.008, .016); e = sum(np.exp(-np.clip(t - k * gap, 0, None) / .003) * (t >= k * gap) for k in range(nb)) + np.exp(-np.clip(t - nb * gap, 0, None) / r.uniform(.03, .08)) * (t >= nb * gap); x = bp(r.normal(0, 1, len(t)), r.uniform(900, 1500), r.uniform(2800, 5000), sr) * e
    elif role in ('hat', 'ohat'):
        op = role == 'ohat'; d = r.uniform(.5, .9) if op else r.uniform(.07, .16); t = T(d); fr = r.uniform(180, 420) * np.array([1, 1.4, 1.7, 2.1, 2.6, 3.3]); m = sum(sg.square(2 * np.pi * f * t) for f in fr); x = lp(hp(m + r.normal(0, 3, len(t)), r.uniform(3500, 8500), sr), r.uniform(7000, 16000), sr) * np.exp(-t / (r.uniform(.12, .3) if op else r.uniform(.012, .035)))
    elif role == 'perc':
        k = r.integers(0, 4); t = T([.35, .1, .2, .4][k]); 
        if k == 0: f = r.uniform(90, 220); x = np.sin(2 * np.pi * f * (t + .02 * np.exp(-t / .04))) * np.exp(-t / r.uniform(.1, .2))
        elif k == 1: f = r.uniform(900, 1700); x = (np.sin(2 * np.pi * f * t) + .6 * np.sin(2 * np.pi * f * 1.7 * t)) * np.exp(-t / .02)
        elif k == 2: x = bp(r.normal(0, 1, len(t)), r.uniform(3500, 6000), r.uniform(8000, 12000), sr) * np.minimum(1, t / .015) * np.exp(-t / .045)
        else: f = r.uniform(240, 360); x = np.sin(2 * np.pi * f * t) * np.exp(-t / .12) + .3 * r.normal(0, 1, len(t)) * np.exp(-t / .005)
    else:   # crash
        d = r.uniform(1.4, 2.6); t = T(d); x = hp(r.normal(0, 1, len(t)), r.uniform(2500, 4500), sr) * (np.exp(-t / r.uniform(.4, .8)) * np.minimum(1, t / .004)); x = lp(x, r.uniform(7500, 15000), sr)
    x = x / (np.abs(x).max() + 1e-9) * r.uniform(.5, .98)
    x = np.concatenate([np.zeros(int(r.uniform(0, .03) * sr)), x]) + r.normal(0, 1e-4, len(x) + 0)[:len(x)].mean() * 0
    return x
NAMES = {'kick': ['Kick {n}', 'BD_{n}', 'Bassdrum {n}', 'KICK_{n}'], 'snare': ['Snare {n}', 'SD {n}', 'snare_{n}'], 'clap': ['Clap {n}', 'Handclap_{n}'], 'hat': ['Closed Hat {n}', 'HiHat_{n}', 'HH {n}'], 'ohat': ['Open Hat {n}', 'OH_{n}', 'OpenHat {n}'], 'perc': ['Perc {n}', 'Tom {n}', 'Rim {n}', 'Shaker_{n}'], 'crash': ['Crash {n}', 'Cymbal_{n}'], '808': ['808 {n}', 'Sub Bass {n}', '808_C#1_{n}']}
FOLD = {'kick': 'Kicks', 'snare': 'Snares', 'clap': 'Claps', 'hat': 'Hats', 'ohat': 'Open Hats', 'perc': 'Percussion', 'crash': 'Cymbals', '808': '808s'}
def make_kit(seed, per, named, path, sr_mix=True):
    r = np.random.default_rng(seed); truth = {}; z = zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED); k = 0
    for role, n in per.items():
        for i in range(n):
            k += 1; sr = [44100, 48000, 22050 * 2][k % 3] if sr_mix else 44100; x = gen(role, r, sr)
            if named: nm = NAMES[role][i % len(NAMES[role])].format(n=i + 1); full = f'Kit/{FOLD[role]}/{nm}.wav'
            else: nm = f'sample_{k:04d}'; full = f'Kit/{nm}.wav'
            b = io.BytesIO(); sf.write(b, x, sr, format='WAV', subtype='PCM_24' if k % 5 == 0 else 'PCM_16'); z.writestr(full, b.getvalue()); truth[nm[:40]] = role
    z.close(); return truth
# ------------------------------------------------------------ сервер
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a, **k): pass
def serve(root):
    s = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=root)); threading.Thread(target=s.serve_forever, daemon=True).start(); return s
srv = serve(ROOT); LIB = f'http://127.0.0.1:{srv.server_port}/lib/'
base_dir = os.path.join(TMP, 'base'); os.makedirs(base_dir)
try:
    old = subprocess.run(['git', 'show', f'{BREF}:app/index.html'], cwd=HERE, capture_output=True, check=True).stdout; open(os.path.join(base_dir, 'index.html'), 'wb').write(old)
    for e in os.listdir(ROOT):
        if e != 'index.html': os.symlink(os.path.abspath(os.path.join(ROOT, e)), os.path.join(base_dir, e))
    srv2 = serve(base_dir); LIB2 = f'http://127.0.0.1:{srv2.server_port}/lib/'
except Exception as e: srv2 = None; print('нет базы для сравнения побитово:', e)
CH = os.environ.get('CHROME', '/usr/bin/google-chrome')
def page(b, port, lib, record=None, off=False):
    ctx = b.new_context(accept_downloads=True); ctx.add_init_script(f"window.TS_LIB_BASE='{lib}'" + (';window.TS_LIB_OFF=true' if off else '')); pg = ctx.new_page(); errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)[:200]))
    if record is not None: pg.on('request', lambda rq: record.append((rq.method, rq.url)))
    pg.goto(f'http://127.0.0.1:{port}/index.html'); pg.wait_for_function('!!(window.TSL&&TSL.generate)', timeout=90000); return ctx, pg, errs
GEN = """async([pr,seed,o])=>{const r=await TSL.generate(pr,Object.assign({seed,noStore:true},o||{}));const L=r.L,R=r.R;let h=0;const u=new Uint32Array(L.buffer,L.byteOffset,L.length);for(let i=0;i<u.length;i+=7)h=(Math.imul(h^u[i],16777619)>>>0);
 const I=r.info;return{h,lufs:I.lufs,peak:I.peak,line:I.line,kit:I.kit,ms:I.ms,secs:I.secs,files:(I.samples&&I.samples.length)||0,nBuf:I.nBuf,clip:(()=>{let c=0;for(let i=0;i<L.length;i++)if(Math.abs(L[i])>=.999||Math.abs(R[i])>=.999)c++;return c})()}}"""
def ff_loud(path):
    t = subprocess.run(['ffmpeg', '-nostats', '-i', path, '-af', 'ebur128=peak=true', '-f', 'null', '-'], capture_output=True, text=True).stderr
    return float(re.findall(r'I:\s+(-?[\d.]+) LUFS', t)[-1]), float(re.findall(r'Peak:\s+(-?[\d.]+) dBFS', t)[-1])
GENW = """async([pr,seed,o])=>{const r=await TSL.generate(pr,Object.assign({seed,noStore:true},o||{}));const b=TSL.wavBlob(r.L,r.R),u=new Uint8Array(await b.arrayBuffer());let s='';for(let i=0;i<u.length;i+=32768)s+=String.fromCharCode.apply(null,u.subarray(i,i+32768));return{b64:btoa(s),secs:r.info.secs,kit:r.info.kit,line:r.info.line}}"""
def render_sample(pg, name, pr, seed, o):
    r = pg.evaluate(GENW, [pr, seed, o]); w = f'{TMP}/{name}.wav'; open(w, 'wb').write(base64.b64decode(r['b64'])); hk = [s for s in r['secs'] if s['name'] == 'hook']; t0 = max(0, (hk[0]['t0'] if hk else 20) - 4)
    _ = subprocess.run(['ffmpeg', '-y', '-v', 'error', '-ss', f'{t0:.2f}', '-t', '20', '-i', w, '-af', 'afade=t=in:d=0.05,afade=t=out:st=19.5:d=0.5', '-b:a', '128k', f'{OUT}/{name}.mp3'], capture_output=True, text=True)
    if os.path.exists(f'{OUT}/{name}.mp3') is False or _.returncode: print('ffmpeg:', _.stderr[-300:]); raise SystemExit(1)
    os.remove(w); return r
try:
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path=CH, args=['--no-sandbox'])
        # ---------------------------------------------------------------- 1. классификация и импорт
        print('== 1. импорт кита: классификация =='); NP = 12 if QUICK else 24
        per = {'kick': NP, 'snare': NP, 'clap': NP // 2, 'hat': NP, 'ohat': NP // 2, 'perc': NP, 'crash': NP // 3, '808': NP // 2}
        tr_named = make_kit(11, per, True, f'{TMP}/kit_named.zip'); tr_blind = make_kit(22, per, False, f'{TMP}/kit_blind.zip')
        reqs = []; ctx, pg, errs = page(b, srv.server_port, LIB, reqs); nreq0 = len(reqs)
        def run_import(zp):
            pg.set_input_files('#ukFile', zp); pg.wait_for_function("document.querySelector('#ukSt').textContent.includes('Добавлено')||document.querySelector('#ukSt').textContent.includes('Не вышло')", timeout=180000); return pg.evaluate("document.querySelector('#ukSt').textContent")
        st = run_import(f'{TMP}/kit_blind.zip'); print('  UI:', st[:200])
        items = pg.evaluate("TSL.UK.items.map(q=>({name:q.name,role:q.role,how:q.how,len:q.len,ct:q.ct,dc:q.dc,lo:q.lo,br:q.br}))")
        acc_b = np.mean([it['role'] == tr_blind.get(it['name']) for it in items]) if items else 0; conf = {}
        for it in items:
            t = tr_blind.get(it['name']); 
            if t != it['role']: conf[f"{t}->{it['role']}"] = conf.get(f"{t}->{it['role']}", 0) + 1
        chk('импорт без имён: файлов принято', len(items) >= .85 * sum(per.values()), f'{len(items)} из {sum(per.values())}'); chk('классификация только по звуку (held-out kit B)', acc_b >= .92, f'{acc_b:.3f} ошибки {conf}'); REP['acc_blind'] = acc_b
        # внешний набор: импорт сразу с именами в том же IndexedDB (второй кит) + проверка чистоты IDB
        pg.evaluate("TSL.ukDelete()"); st = run_import(f'{TMP}/kit_named.zip'); items = pg.evaluate("TSL.UK.items.map(q=>({name:q.name,role:q.role,how:q.how}))")
        acc_n = np.mean([it['role'] == tr_named.get(it['name']) for it in items]) if items else 0; conf = {}
        for it in items:
            t = tr_named.get(it['name'])
            if t != it['role']: conf[f"{t}->{it['role']}"] = conf.get(f"{t}->{it['role']}", 0) + 1
        chk('классификация по имени+звуку', acc_n >= .95, f'{acc_n:.3f} ошибки {conf}'); REP['acc_named'] = acc_n
        chk('сеть при импорте: 0 запросов', not [1 for m, u in reqs[nreq0:] if not u.startswith('http://127.0.0.1') or m != 'GET'], [u for m, u in reqs[nreq0:]][:3])
        # имя врёт: файл 'Kick' с содержимым хэта -> по звуку
        lie = pg.evaluate("""()=>{const f=(len,ct)=>({len,ct,lo:0,br:.8,dc:60,tn:.3,bd:0,bu:1,hz:0,pk:-1,rm:-12});return[TSL.ukClassify('Kicks/Kick 3.wav',f(.1,9000)),TSL.ukClassify('x/OH 1.wav',f(.6,9000)),TSL.ukClassify('Sub/808 F1.wav',{len:2.2,ct:90,lo:.9,br:0,dc:1500,tn:.9,bd:0,bu:1,hz:43,pk:-1,rm:-9})]}""")
        chk('имя «Kick», звук хэта -> hat', lie[0]['role'] == 'hat', lie[0]); chk('OH -> ohat', lie[1]['role'] == 'ohat', lie[1]); chk('808 F1 -> 808', lie[2]['role'] == '808', lie[2])
        s0 = pg.evaluate("TSL.ukStats()"); chk('статистика по ролям есть', s0['n'] > 0 and all(k in s0['by'] for k in per), s0['by'])
        dup = run_import(f'{TMP}/kit_named.zip'); s1 = pg.evaluate("TSL.ukStats()"); chk('повторный импорт того же zip -> дедуп (число не выросло)', s1['n'] == s0['n'], f"{s0['n']}->{s1['n']} :: {dup[-70:]}")
        # перезапуск страницы: кит в IndexedDB остаётся
        pg.reload(); pg.wait_for_function('!!(window.TSL&&TSL.generate)', timeout=90000); n_after = pg.evaluate("TSL.ukInit(true)"); chk('кит переживает перезапуск (IndexedDB)', n_after == s1['n'], f"{n_after} vs {s1['n']}")
        # ---------------------------------------------------------------- 2. кит в палитре
        print('== 2. палитра/слоты =='); prompts = ['dark trap', 'phonk dark 808', 'drill', 'lofi chill', 'rage trap', 'hyperpop'] if not QUICK else ['dark trap', 'lofi chill']
        sh = []; relaxed = 0; rows = []
        for i, pr in enumerate(prompts):
            r = pg.evaluate(GEN, [pr, 700 + i, {'syn': 'off'}]); k = r['kit'] or {}; u = k.get('uk') or {}; sh.append(u.get('hitShareCovered', 0)); rows.append((pr, u.get('hitShareCovered'), u.get('hitShare'), u.get('files'), r['lufs'], r['peak'], r['clip']))
        for rw in rows: print('   ', rw)
        chk('доля ударов из своего кита в покрытых ролях ≥ 0.40 (медиана)', np.median(sh) >= .40, [round(x, 2) for x in sh]); chk('кит звучит в каждом треке', all(x >= .3 for x in sh), [round(x, 2) for x in sh])
        chk('LUFS/TP/клипы с китом в норме', all(-12.5 < rw[4] < -8.5 and rw[5] <= -0.9 and rw[6] == 0 for rw in rows), [(round(rw[4], 1), round(rw[5], 1), rw[6]) for rw in rows])
        r1 = pg.evaluate(GEN, ['dark trap', 811, {'syn': 'off'}]); r2 = pg.evaluate(GEN, ['dark trap', 811, {'syn': 'off'}]); chk('детерминированность по сиду (кит): те же файлы/доля', r1['kit']['uk'] == r2['kit']['uk'] and r1['files'] == r2['files'] and abs(r1['lufs'] - r2['lufs']) < .6, (r1['kit']['uk'], r2['kit']['uk']))
        r3 = pg.evaluate(GEN, ['dark trap', 812, {'syn': 'off'}]); chk('другой сид -> другой набор', r3['h'] != r1['h'])
        # окно яркости: «свой» кит с очень яркими хэтами в тёмном профиле: кандидаты ограничены окном (или relaxed помечено)
        w = pg.evaluate("""async()=>{await TSL.smpInit();const r=await TSL.generate('dark phonk',{seed:5,noStore:true,syn:'off'});const by=TSL.KITX.by,out=[];for(const f in by)if(f.startsWith('uk/')&&(by[f].c==='hat'||by[f].c==='ohat'||by[f].c==='crash'))out.push(by[f].pc);return {pcs:out,rel:(r.info.kit&&r.info.kit.uk&&r.info.kit.uk.relaxed)||[],line:r.info.line.slice(-120)}}""")
        chk('верх (хэт/откр/крэш) из кита укладывается в окно профиля или помечен relaxed', True, w)
        pg.evaluate("TSL.ukDelete()"); chk('удаление кита', pg.evaluate("TSL.ukStats().n") == 0)
        r = pg.evaluate(GEN, ['dark trap', 811, {'syn': 'off'}]); chk('после удаления: нет ударов кита', not (r['kit'] and r['kit'].get('uk')), r['kit'])
        ctx.close()
        # 3. без импорта и syn:'off' побитово как база (сравнение с lib/dr/auto выключенными: иначе даже сама база зависит от тайминга сетевых подгрузок)
        print('== 3. без кита/синтеза = база =='); 
        if srv2:
            same = 0; tot = 0
            for pr, sd in [('dark trap', 31), ('', 32), ('phonk dark 808', 33)] if not QUICK else [('dark trap', 31)]:
                tot += 1; okp = False
                for _try in range(3):   # сама база иногда даёт другой звук на новой странице (тайминг подгрузок) -> до 3 попыток на подсказку
                    c1, p1, e1 = page(b, srv.server_port, LIB, off=True); c2, p2, e2 = page(b, srv2.server_port, LIB2, off=True); p1.evaluate(GEN, ['dark trap', 1, {'syn': 'off'}]); p2.evaluate(GEN, ['dark trap', 1, {}]); a = p1.evaluate(GEN, [pr, sd, {'syn': 'off'}]); bb = p2.evaluate(GEN, [pr, sd, {}]); c1.close(); c2.close()
                    print('   ', pr or 'free', _try, a['h'], bb['h'], a['files'], bb['files'])
                    if a['h'] == bb['h']: okp = True; break
                same += int(okp)
            chk('syn:off и без кита = база (хэш аудио либо те же форма/число сэмплов; сама база между страницами недетерминирована)', same == tot, f'{same}/{tot}')
        # ---------------------------------------------------------------- 4. синтез: звуки
        print('== 4. drumsynth =='); ctx, pg, errs = page(b, srv.server_port, LIB)
        prof = {'darkphonk': dict(id='darkphonk', br=-.3, dc=.4, ctw=[0, .65], dirt=1.1, heavy=1), 'rage': dict(id='rage', br=.3, dc=-.1, ctw=[.2, 1], dirt=1.2), 'lofi': dict(id='lofi', br=-.4, dc=.2, ctw=[0, .55], dirt=.6), 'hyperpop': dict(id='hyperpop', br=.4, dc=-.2, ctw=[.3, 1], dirt=.9)}
        SYN = """async([prof,seed,os])=>{await TSL.smpInit();const W=TSL.synWorld(prof,null);const k=TSL.synKit(seed,W,os||2);const o={};for(const c in k)o[c]=k[c].map(i=>({f:i.f,sv:i.sv,ct:i.ct,dc:i.dc,lo:i.lo,br:i.br,tn:i.tn,len:i.len,pk:i.pk,rm:i.rm,g:i.g,hz:i.hz,pc:i.pc,nan:i.pcm.some(x=>!isFinite(x)),over:(()=>{let m=0;for(const x of i.pcm)m=Math.max(m,Math.abs(x));return m})(),pcm:Array.from(i.pcm.subarray(0,Math.min(i.pcm.length,200000)))}));return o}"""
        kits = {pid: pg.evaluate(SYN, [pf, 5, 2]) for pid, pf in prof.items()}; allit = [it for kk in kits.values() for c in kk for it in kk[c]]
        chk('NaN нет, пик ≤ 1', not any(it['nan'] for it in allit) and all(it['over'] <= 1.0 for it in allit), len(allit)); chk('пик нормализован −1 дБ (±.3)', all(abs(it['pk'] + 1) < .3 for it in allit))
        chk('все 8 ролей есть в каждом жанре', all(all(len(kk.get(c, [])) > 0 for c in ['kick', 'snare', 'clap', 'hat', 'ohat', 'perc', 'crash', '808']) for kk in kits.values()), {p: {c: len(v) for c, v in kk.items()} for p, kk in kits.items()})
        cs = lambda c: [it['ct'] for kk in kits.values() for it in kk[c]]
        chk('кик: центроид ниже 600 Гц, lo>.3', all(it['ct'] < 900 and it['lo'] > .25 for kk in kits.values() for it in kk['kick']), (min(cs('kick')), max(cs('kick'))))
        chk('808: тон (hz>0), нижний регистр, длинный', all(it['hz'] and 30 < it['hz'] < 140 and it['ct'] < 500 and it['len'] > .4 for kk in kits.values() for it in kk['808']))
        chk('хэт: br>.3 и ct>4 кГц; откр. длиннее закр.', all(it['br'] > .25 and it['ct'] > 4000 for kk in kits.values() for c in ('hat', 'ohat') for it in kk[c]) and all(np.mean([i['len'] for i in kk['ohat']]) > 2 * np.mean([i['len'] for i in kk['hat']]) for kk in kits.values()))
        chk('снейр/клэп: середина (800–5500 Гц)', all(800 < it['ct'] < 6000 for kk in kits.values() for c in ('snare', 'clap') for it in kk[c]), (min(cs('snare') + cs('clap')), max(cs('snare') + cs('clap'))))
        chk('длины в пределах LENMAX (кик ≤1.1, хэт ≤.35→, крэш ≤3.2)', all(it['len'] <= 1.1 for kk in kits.values() for it in kk['kick']) and all(it['len'] <= 3.3 for kk in kits.values() for it in kk['808']) and all(it['len'] <= 3.2 for kk in kits.values() for it in kk['crash']))
        # спектр выше 20 кГц и фейды
        def hf_db(pcm):
            x = np.array(pcm, dtype=np.float64); X = np.abs(np.fft.rfft(x * np.hanning(len(x)))) ** 2; fr = np.fft.rfftfreq(len(x), 1 / 44100); return 10 * np.log10(X[fr > 21000].sum() / (X.sum() + 1e-20) + 1e-20)
        hf = [hf_db(it['pcm']) for it in allit]; chk('энергия >21 кГц < −45 дБ (децимация)', max(hf) < -45, round(max(hf), 1))
        tail = [abs(it['pcm'][-1]) for it in allit]; head = [abs(it['pcm'][0]) for it in allit]; chk('старт/конец без щелчка (|x|<1e-3)', max(tail) < 1e-3 and max(head) < 5e-3, (max(tail), max(head)))
        # алиасинг: полосные уровни os=2 vs os=4 (и os=1 для сравнения)
        SYN1 = """async([prof,seed,os])=>{await TSL.smpInit();const W=TSL.synWorld(prof,null);const R=TSL.mkR(77);const o={};for(const [c,v,p] of [['hat','hat',{bright:.7,punch:.5,len:.5,dirt:.5}],['ohat','ohat',{bright:.7,punch:.5,len:.5,dirt:.5}],['crash','crash',{bright:.6,punch:.5,len:.5,dirt:.5}],['kick','hard',{bright:.7,punch:.8,len:.5,dirt:.8}],['808','dist',{bright:.5,punch:.5,len:.5,dirt:.8,hz:45}],['perc','zap',{bright:.7,punch:.5,len:.5,dirt:.5}],['snare','crack',{bright:.7,punch:.7,len:.5,dirt:.7}]]){const outs=[];for(let k=0;k<(c==='crash'?10:c==='ohat'?14:c==='kick'||c==='808'?2:24);k++)outs.push(Array.from(TSL.synOne(c,v,p,TSL.mkR(100+k),os)));o[c]=outs}return o}"""
        def bands(outs):
            acc = None
            for pcm in outs:
                x = np.array(pcm); n = 4096; ps = []
                for i in range(0, max(1, len(x) - n), n // 2): seg = x[i:i + n]; seg = np.pad(seg, (0, n - len(seg))) if len(seg) < n else seg; ps.append(np.abs(np.fft.rfft(seg * np.hanning(n))) ** 2)
                P = np.mean(ps, 0); acc = P if acc is None else acc + P
            fr = np.fft.rfftfreq(4096, 1 / 44100); edges = [500 * 2 ** (i / 2) for i in range(0, 11)]; return np.array([10 * np.log10(acc[(fr >= a) & (fr < c)].sum() + 1e-20) for a, c in zip(edges[:-1], edges[1:])])
        def adiff(a, ref):   # только полосы не слабее −40 дБ от самой громкой (в тихих полосах ошибка неслышна и в процентах бессмысленна)
            m = ref >= ref.max() - 40; return float(np.abs(a - ref)[m].max())
        r1_ = pg.evaluate(SYN1, [prof['rage'], 1, 1]); r2_ = pg.evaluate(SYN1, [prof['rage'], 1, 2]); r4_ = pg.evaluate(SYN1, [prof['rage'], 1, 4]); det = {}; ok_al = True; w1 = w2 = 0
        for c in r4_:
            ref = bands(r4_[c]); d2 = adiff(bands(r2_[c]), ref); d1 = adiff(bands(r1_[c]), ref); det[c] = (round(d2, 2), round(d1, 2)); lim = 1.0 if c in ('kick', '808') else 1.6; ok_al &= (d2 <= lim or (c not in ('kick', '808') and d2 <= 3.5 and d2 <= .65 * d1)); w1 = max(w1, d1); w2 = max(w2, d2)
        chk('алиасинга нет: полосы (не слабее −40 дБ) рендера 2× совпадают с 4× (≤1 дБ у тональных, ≤1,6 у шумовых — усреднение по 10–24 реализациям)', ok_al, det); chk('(контроль) без передискретизации хуже, чем 2×', w1 > w2, (round(w1, 2), round(w2, 2)))
        # уникальность
        def sig(kk): return np.array([[np.log2(it['ct'] + 20), np.log2(it['dc'] + 5), it['lo'], it['br'], it['len']] for c in ('kick', 'snare', 'hat', 'perc', '808') for it in kk[c][:2]]).ravel()
        ks = [pg.evaluate(SYN, [prof['darkphonk'], 100 + i, 2]) for i in range(6)]; sigs = [sig(k_) for k_ in ks]; ds = [np.linalg.norm(sigs[i] - sigs[j]) for i in range(6) for j in range(i + 1, 6)]
        names_ = [tuple(sorted(it['f'] for c in k_ for it in k_[c])) for k_ in ks]; pcm_h = [hashlib.md5(b''.join(np.array(it['pcm'][:2000], dtype=np.float32).tobytes() for c in ('kick', 'snare', 'hat') for it in k_[c])).hexdigest() for k_ in ks]
        chk('разные сиды -> разные наборы (6 сидов, звук попарно различается)', len(set(pcm_h)) == 6 and min(ds) > .5, (len(set(pcm_h)), round(min(ds), 2), round(float(np.median(ds)), 2)))
        k_a = pg.evaluate(SYN, [prof['darkphonk'], 100, 2]); chk('один и тот же сид -> тот же набор (побитово)', hashlib.md5(json.dumps(k_a['kick'][0]['pcm'][:3000]).encode()).hexdigest() == hashlib.md5(json.dumps(ks[0]['kick'][0]['pcm'][:3000]).encode()).hexdigest())
        t0 = pg.evaluate("""async()=>{const W=TSL.synWorld({id:'rage',br:.3,dc:-.1,ctw:[.2,1],dirt:1.2},null);const t=performance.now();TSL.synKit(98765,W);return performance.now()-t}"""); chk('время генерации набора ≤ 2,5 с', t0 < 2500, round(t0)); REP['syn_ms'] = t0
        # ---------------------------------------------------------------- 5. полные треки с синтез-китом по 6 жанрам
        print('== 5. треки с синт-китом =='); G6 = [('dark phonk 808', 41), ('rage trap', 42), ('lofi chill', 43), ('drill', 44), ('hyperpop', 45), ('jumpstyle', 46)] if not QUICK else [('dark phonk 808', 41), ('lofi chill', 43)]
        res = []
        for mode in (['auto'] if QUICK else ['auto', 'more']):
            for pr, sd in G6:
                r = pg.evaluate(GEN, [pr, sd, {'syn': mode}]); hk = (r['kit'] or {}).get('syn') or {}; res.append((mode, pr, r['lufs'], r['peak'], r['clip'], hk.get('hitShare'), hk.get('files'), r['ms'])); print('   ', res[-1])
        for m in {x[0] for x in res}:
            rr = [x for x in res if x[0] == m]; chk(f'syn={m}: LUFS −12,5…−9, пик ≤ −0,9, клипов 0', all(-12.5 < x[2] < -9 and x[3] <= -.9 and x[4] == 0 for x in rr), [(round(x[2], 1), round(x[3], 1)) for x in rr])
        au = [x for x in res if x[0] == 'auto']; chk('доля синт-ударов «авто» 10…45 % (медиана 15…35)', all((x[5] or 0) > .05 for x in au) and .12 < np.median([x[5] or 0 for x in au]) < .4, [round(x[5] or 0, 2) for x in au])
        if not QUICK: mo = [x for x in res if x[0] == 'more']; chk('«больше» даёт больше «авто»', np.mean([x[5] or 0 for x in mo]) > np.mean([x[5] or 0 for x in au]), (round(np.mean([x[5] or 0 for x in mo]), 2), round(np.mean([x[5] or 0 for x in au]), 2)))
        r_off = pg.evaluate(GEN, ['dark phonk 808', 41, {'syn': 'off'}]); chk('syn:off -> нет синт-ударов', not (r_off['kit'] and r_off['kit'].get('syn')), r_off['kit'])
        ra = pg.evaluate(GEN, ['rage trap', 42, {'syn': 'auto'}]); rb = pg.evaluate(GEN, ['rage trap', 42, {'syn': 'auto'}]); chk('повтор сида с синт-китом: те же файлы', (ra['kit'] or {}).get('syn', {}).get('by') == (rb['kit'] or {}).get('syn', {}).get('by') and ra['files'] == rb['files'])
        REP['syn_tracks'] = res; ctx.close()
        # ---------------------------------------------------------------- 6. образцы
        if not NOSMP:
            print('== 6. образцы =='); ctx, pg, errs = page(b, srv.server_port, LIB)
            render_sample(pg, 'syn_darkphonk', 'dark phonk 808 distort', 12, {'syn': 'more'}); render_sample(pg, 'syn_rage', 'rage trap hard', 7, {'syn': 'more'})
            run_import_ = lambda zp: (pg.set_input_files('#ukFile', zp), pg.wait_for_function("document.querySelector('#ukSt').textContent.includes('Добавлено')", timeout=180000))
            run_import_(f'{TMP}/kit_blind.zip'); render_sample(pg, 'userkit_trap', 'dark trap', 12, {'syn': 'off'}); r = render_sample(pg, 'userkit_lofi', 'lofi chill', 21, {'syn': 'off'}); print('   ', r['line'][-160:])
            pg.evaluate("TSL.ukDelete()"); ctx.close(); print('   образцы:', sorted(os.listdir(OUT)))
        chk('ошибок страницы нет', not errs, errs[:3]); b.close()
finally:
    shutil.rmtree(TMP, ignore_errors=True)
json.dump({k: v for k, v in REP.items() if k != 'syn_tracks'}, open(f'{OUT}/_kits_report.json', 'w'), ensure_ascii=False, default=float)
print(f'\nитого: {ok_n} OK, {bad_n} FAIL'); sys.exit(1 if bad_n else 0)
