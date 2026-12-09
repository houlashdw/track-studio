#!/usr/bin/env python3
"""Проверка вокалоид-голоса (локальный режим v10) без ушей: headless Chrome → настоящий app/index.html.
Запуск: python3 tools/test_vox.py [папка_вывода] [папка_mp3]   (playwright, numpy, soundfile, ffmpeg; Chrome — /usr/bin/google-chrome или CHROME=...)
Проверяет (8 треков = 4 профиля x 2 сида, голос включён словом «vocaloid» в подсказке):
 нет NaN/тишины; RMS и доля активных кадров стема голоса; спектральный центроид стема > 1,8 кГц; формантный тест (LPC по удержанным гласным: F1/F2 в диапазоне x fs);
 точность высоты (автокорреляция по нотам хука против нот лида: медиана ошибки < 35 цент); истинный пик <= -0,5, LUFS -10,9..-9,0, клипов нет, хук > остальное;
 прибавка времени сборки <= 2,5 с (тот же сид без голоса); тот же сид без слова голоса даёт тот же инструментал (темп/тональность); разные сиды -> разный голос (fs, слоги, центроид);
 повтор сида даёт те же параметры голоса. Также сохраняет mp3 по 20 с хука (по одному на профиль) в папку mp3."""
import sys, os, json, base64, re, subprocess, threading, http.server, functools
import numpy as np, soundfile as sf
from playwright.sync_api import sync_playwright
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app')
OUT = sys.argv[1] if len(sys.argv) > 1 else '/tmp/vox_out'; MP3 = sys.argv[2] if len(sys.argv) > 2 else '/home/claude/out_vox'
os.makedirs(OUT, exist_ok=True); os.makedirs(MP3, exist_ok=True)
PROFS = [('dark phonk', 'darkphonk'), ('glitchcore glitch distort', 'glitchcore'), ('cinematic piano', 'cinematic'), ('jump', 'jump')]; SEEDS = [111, 222]
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a, **k): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=ROOT)); threading.Thread(target=srv.serve_forever, daemon=True).start()
url = f'http://127.0.0.1:{srv.server_port}/index.html'; LIBURL = f'http://127.0.0.1:{srv.server_port}/lib/'
B64 = "(a)=>{const u=new Uint8Array(a.buffer,a.byteOffset,a.byteLength);let s='';for(let i=0;i<u.length;i+=32768)s+=String.fromCharCode.apply(null,u.subarray(i,i+32768));return btoa(s)}"
JS = """async([pr,seed,vox])=>{const b64=%s;const r=await TSL.generate(pr,{seed,noStore:true,keepStems:true});const b=TSL.wavBlob(r.L,r.R),u=new Uint8Array(await b.arrayBuffer());let s='';for(let i=0;i<u.length;i+=32768)s+=String.fromCharCode.apply(null,u.subarray(i,i+32768));
 const st=TSL.stems||{};return{info:r.info,wav:btoa(s),vx:st.vx?b64(st.vx):null,vox:TSL.lastVox||null,ev:(TSL.lastEvents&&TSL.lastEvents.vox)||null}}""" % B64
def f32(b): return np.frombuffer(base64.b64decode(b), dtype=np.float32)
res = {}
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox'])
    ctx = b.new_context(); ctx.add_init_script(f"window.TS_LIB_BASE='{LIBURL}'"); pg = ctx.new_page(); errs = []; pg.on('pageerror', lambda e: errs.append(str(e)[:200]))
    pg.goto(url); pg.wait_for_function('!!window.TSL', timeout=30000)
    pg.evaluate(JS, ['trap', 5, 0])   # прогрев
    for pr, pid in PROFS:
        for sd in SEEDS:
            on = pg.evaluate(JS, [pr + ' vocaloid', sd, 1]); off = pg.evaluate(JS, [pr, sd, 0])
            res[(pid, sd)] = (on, off)
    again = pg.evaluate(JS, ['dark phonk vocaloid', 111, 1])
    # формантный тест: удержанные гласные (146 Гц) при разных fs
    FT = pg.evaluate("""()=>{const o={};for(const v of ['a','i','u','e','o'])for(const fs of [1.12,1.18,1.25]){const r=TSL.voxTest(v,43,fs,1.0);o[v+'_'+fs]=r.b64;}return{b:o,VOW:Object.fromEntries(Object.entries(TSL.VOW).map(([k,x])=>[k,x.f]))}}""")
    b.close()
def ff_loud(path):
    t = subprocess.run(['ffmpeg', '-nostats', '-i', path, '-af', 'ebur128=peak=true', '-f', 'null', '-'], capture_output=True, text=True).stderr
    return float(re.findall(r'I:\s+(-?[\d.]+) LUFS', t)[-1]), float(re.findall(r'Peak:\s+(-?[\d.]+) dBFS', t)[-1])
def lpc_formants(x, sr, f0=97.99):
    """Огибающая по гармоникам удержанной гласной (f0 известна): амплитуды k*f0, локальные максимумы по огибающей в 150..3500 Гц.
    (LPC для близких F1/F2 у a/u/o сливает пики, поэтому берём пики огибающей гармоник.)"""
    x = x[int(.2 * sr):int(.8 * sr)]; n = len(x); X = np.abs(np.fft.rfft(x * np.hanning(n), 1 << 17)); fr = np.fft.rfftfreq(1 << 17, 1 / sr)
    A = np.array([X[(fr > k * f0 - 15) & (fr < k * f0 + 15)].max() for k in range(1, 45)]); Ad = 20 * np.log10(A + 1e-12); F = np.arange(1, 45) * f0
    pk = [F[k] for k in range(1, len(A) - 1) if Ad[k] > Ad[k - 1] and Ad[k] >= Ad[k + 1] and 150 < F[k] < 3500]
    return pk
def f0_acf(seg, sr, f_exp):
    seg = seg - seg.mean(); n = len(seg)
    if n < 600 or np.abs(seg).max() < 1e-7: return None
    ac = np.correlate(seg, seg, 'full')[n - 1:]; lo = int(sr / (f_exp * 2 ** (1.5 / 12))); hi = int(sr / (f_exp / 2 ** (1.5 / 12)))
    if hi >= n: return None
    k = lo + int(np.argmax(ac[lo:hi + 1]))
    if 0 < k < n - 1:
        y0, y1, y2 = ac[k - 1], ac[k], ac[k + 1]; d = y0 - 2 * y1 + y2; k = k + (.5 * (y0 - y2) / d if d != 0 else 0)
    return sr / k
def cent_stft(x, sr):
    n = 2048; w = np.hanning(n); fr = np.fft.rfftfreq(n, 1 / sr); en = [np.sum(x[i:i + n] ** 2) for i in range(0, len(x) - n, n)]; thr = max(en) * 1e-3 if en else 1; cs = []
    for k, i in enumerate(range(0, len(x) - n, n)):
        if en[k] > thr: S = np.abs(np.fft.rfft(x[i:i + n] * w)); cs.append((S * fr).sum() / S.sum())
    return float(np.mean(cs)) if cs else 0
ok = True; rows = []; SR = 44100; fails = []; dts = []; vms = []
def chk(c, msg):
    global ok
    if not c: ok = False; fails.append(msg)
for (pid, sd), (on, off) in res.items():
    inf = on['info']; vx = inf['vox']; tag = f'{pid}_{sd}'
    open(f'{OUT}/{tag}.wav', 'wb').write(base64.b64decode(on['wav'])); path = f'{OUT}/{tag}.wav'; x, sr = sf.read(path); m = x.mean(1); I, tp = ff_loud(path)
    s = f32(on['vx']) if on['vx'] else np.zeros(10); fin = np.isfinite(s).all(); act = np.abs(s) > 1e-4; actf = act.mean(); rmsA = 20 * np.log10(np.sqrt(np.mean(s[act] ** 2)) + 1e-12) if act.any() else -99
    cen = cent_stft(s, SR); notes = on['vox']['notes'] if on['vox'] else []; perr = []
    for n in notes:
        if not n['hook'] or n['d'] < .25: continue
        a = int((n['t'] + .09) * SR); b_ = int((n['t'] + min(n['d'], .45) - .03) * SR); f = f0_acf(s[a:b_], SR, 440 * 2 ** ((n['m'] - 69) / 12))
        if f: perr.append(abs(1200 * np.log2(f / (440 * 2 ** ((n['m'] - 69) / 12)))))
    med = float(np.median(perr)) if perr else 99
    secs = inf['secs']; rms = lambda a, b_: 10 * np.log10(np.mean(m[int(a * sr):int(b_ * sr)] ** 2) + 1e-12)
    hk = [rms(c['t0'], c['t1']) for c in secs if c['name'] == 'hook']; rest = [rms(c['t0'], c['t1']) for c in secs if c['name'] in ('verse', 'break', 'intro')]
    hkx = [c for c in secs if c['name'] == 'hook'][0]; ia, ib = int(hkx['t0'] * SR), int(hkx['t1'] * SR); sv = s[ia:ib]; va = np.abs(sv) > 1e-4
    vrel = (20 * np.log10(np.sqrt(np.mean(sv[va] ** 2)) + 1e-12) - 10 * np.log10(np.mean(m[ia:ib] ** 2) + 1e-12)) if va.any() else -99
    dt = (inf['ms'] - off['info']['ms']) / 1000; same = inf['bpm'] == off['info']['bpm'] and inf['key'] == off['info']['key'] and inf['profile'] == off['info']['profile']
    chk(fin and on['info']['vox']['bad'] == 0, f'{tag}: NaN'); chk(actf > .08, f'{tag}: тихо/мало голоса {actf:.2f}'); chk(-45 < rmsA < -6, f'{tag}: RMS голоса {rmsA:.1f}')
    chk(cen > 1800, f'{tag}: центроид {cen:.0f}'); chk(med < 35, f'{tag}: высота {med:.1f} цент'); chk(tp <= -.5, f'{tag}: ист.пик {tp}'); chk(-10.9 <= I <= -9.0, f'{tag}: LUFS {I}')
    chk(np.abs(x).max() < .9999, f'{tag}: клип'); chk(np.mean(hk) > np.mean(rest), f'{tag}: хук не громче'); dts.append(dt); vms.append(sum(vx['ms'][:2]) / 1000); chk(vms[-1] <= 2.5, f'{tag}: голос считается {vms[-1]:.1f} с'); chk(same, f'{tag}: инструментал изменился голосом'); chk(vx['nHook'] > 8, f'{tag}: мало нот хука')
    vrel = vx['rel']; chk(-9.5 < vrel < -2, f'{tag}: голос относительно хука {vrel:.1f} дБ')
    rows.append((tag, I, tp, rmsA, actf, cen, med, vrel, dt, vx['nHook'], vx['n'], vx['fs'], vx['syl'][:30], np.mean(hk) - np.mean(rest)))
    if sd == SEEDS[0]:
        a = int(hkx['t0'] * sr) + int(2 * sr); seg = x[a:a + 20 * sr]; wav = f'{OUT}/{pid}_hook.wav'; sf.write(wav, seg, sr)
        subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', wav, '-af', f'afade=t=in:d=0.05,afade=t=out:st={len(seg)/sr-.6:.2f}:d=0.6', '-b:a', '192k', f'{MP3}/vocaloid_{pid}.mp3'])
print('трек | LUFS | tp | RMS голоса | активн | центроид | ошибка высоты цент | голос/хук дБ | +время с | нот хук/всего | fs | слоги | хук-остальное дБ')
for r in rows: print(f'{r[0]:16s} {r[1]:6.1f} {r[2]:5.1f} {r[3]:6.1f} {r[4]:.2f} {r[5]:6.0f} {r[6]:5.1f} {r[7]:6.1f} {r[8]:+.1f} {r[9]}/{r[10]} {r[11]} [{r[12]}] {r[13]:.1f}')
chk(float(np.median(dts)) <= 2.5, f'медиана прибавки сборки {np.median(dts):.1f} с'); print(f'\nприбавка времени сборки (разность двух запусков): медиана {np.median(dts):.1f} с, макс {max(dts):.1f}; сам голос (рендер+шина): среднее {np.mean(vms):.1f} с, макс {max(vms):.1f}')
# разные сиды — разный голос
for _, pid in PROFS:
    a, b_ = res[(pid, SEEDS[0])][0]['info']['vox'], res[(pid, SEEDS[1])][0]['info']['vox']; chk(a['fs'] != b_['fs'] and a['syl'] != b_['syl'] and a['motif'] != b_['motif'], f'{pid}: голос двух сидов не различается')
cs = [r[5] for r in rows]; fs_all = {r[11] for r in rows}; chk(len(fs_all) >= 6, f'мало разных fs: {len(fs_all)}')
a0 = res[('darkphonk', 111)][0]['info']['vox']; chk(again['info']['vox']['fs'] == a0['fs'] and again['info']['vox']['syl'] == a0['syl'] and again['info']['vox']['n'] == a0['n'], 'повтор сида: другой голос')
# формантный тест
print('\nформанты (пики огибающей гармоник, 98 Гц): гласная fs | F1,F2 измерено | ожидание')
bad = 0; tot = 0
for k, bv in FT['b'].items():
    v, fs = k.split('_'); fs = float(fs); x = np.frombuffer(base64.b64decode(bv), dtype=np.float32).astype(float); F = lpc_formants(x, SR); e1, e2 = [FT['VOW'][v][0] * fs, FT['VOW'][v][1] * fs]
    got1 = min(F, key=lambda f: abs(f - e1)) if F else 0; got2 = min(F, key=lambda f: abs(f - e2)) if F else 0; tot += 1; good = abs(got1 / e1 - 1) < .16 and abs(got2 / e2 - 1) < .16; bad += not good
    print(f'  {v} {fs}: F1 {got1:.0f}/{e1:.0f}  F2 {got2:.0f}/{e2:.0f} {"ok" if good else "?"}')
chk(bad <= 2, f'формант: {bad}/{tot} вне допуска')
print(f'\nцентроид стема {min(cs):.0f}..{max(cs):.0f} Гц; разных fs {len(fs_all)}; ошибки страницы {errs}'); chk(not errs, f'ошибки страницы {errs}')
for f_ in fails: print('FAIL', f_)
print('ИТОГ:', 'OK' if ok else 'ЕСТЬ ЗАМЕЧАНИЯ')
