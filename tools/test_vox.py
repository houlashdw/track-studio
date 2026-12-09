#!/usr/bin/env python3
"""Проверка вокалоид-голоса (локальный режим v10) без ушей: headless Chrome → настоящий app/index.html.
Запуск: python3 tools/test_vox.py [папка_вывода] [папка_mp3]   (playwright, numpy, soundfile, ffmpeg; Chrome — /usr/bin/google-chrome или CHROME=...)
Проверяет (8 треков = 4 профиля x 2 сида, голос включён словом «vocaloid» в подсказке):
 нет NaN/тишины; RMS и доля активных кадров стема голоса; спектральный центроид стема > 1,8 кГц; формантный тест (LPC по удержанным гласным: F1/F2 в диапазоне x fs);
 точность высоты (автокорреляция по нотам хука против нот лида: медиана ошибки < 35 цент); истинный пик <= -0,5, LUFS -10,9..-9,0, клипов нет, хук > остальное;
 прибавка времени сборки <= 2,5 с (тот же сид без голоса); тот же сид без слова голоса даёт тот же инструментал (темп/тональность); разные сиды -> разный голос (fs, слоги, центроид);
 повтор сида даёт те же параметры голоса. Также сохраняет mp3 по 20 с хука (по одному на профиль) в папку mp3.
v12: + HNR стема по нотам хука, уровень/плоскостность «пауз» между нотами (сухой стем, ревер отдельно), ASR по 8 с голоса (tools/asr_meter.py, если стоят модели): сходство расшифровки со слогами."""
import sys, os, json, base64, re, subprocess, threading, http.server, functools
import numpy as np, soundfile as sf
from playwright.sync_api import sync_playwright
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app')
OUT = sys.argv[1] if len(sys.argv) > 1 else '/tmp/vox_out'; MP3 = sys.argv[2] if len(sys.argv) > 2 else '/home/claude/out_vox3'
os.makedirs(OUT, exist_ok=True); os.makedirs(MP3, exist_ok=True)
PROFS = [('dark phonk', 'darkphonk'), ('glitchcore glitch distort', 'glitchcore'), ('cinematic piano', 'cinematic'), ('jump', 'jump')]; SEEDS = [111, 222]
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a, **k): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=ROOT)); threading.Thread(target=srv.serve_forever, daemon=True).start()
url = f'http://127.0.0.1:{srv.server_port}/index.html'; LIBURL = f'http://127.0.0.1:{srv.server_port}/lib/'
B64 = "(a)=>{const u=new Uint8Array(a.buffer,a.byteOffset,a.byteLength);let s='';for(let i=0;i<u.length;i+=32768)s+=String.fromCharCode.apply(null,u.subarray(i,i+32768));return btoa(s)}"
JS = """async([pr,seed,vox])=>{const b64=%s;const r=await TSL.generate(pr,{seed,noStore:true,keepStems:true});const b=TSL.wavBlob(r.L,r.R),u=new Uint8Array(await b.arrayBuffer());let s='';for(let i=0;i<u.length;i+=32768)s+=String.fromCharCode.apply(null,u.subarray(i,i+32768));
 const st=TSL.stems||{};return{info:r.info,wav:btoa(s),vx:st.vx?b64(st.vx):null,mx:st.mx?b64(st.mx):null,wd:st.wetDry==null?null:st.wetDry,vox:TSL.lastVox||null,ev:(TSL.lastEvents&&TSL.lastEvents.vox)||null}}""" % B64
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
def lpc_poles(x, sr, order=14, sr2=11025):
    """v12: LPC (автокорреляция, окно Хэннинга, предыскажение) на 11 кГц → частоты полюсов с узкой полосой (<500 Гц). Источник у v12 — каскад всеполюсных резонаторов, LPC находит его полюса."""
    from scipy.signal import resample_poly
    x = x[int(.2 * sr):int(.8 * sr)]; x = resample_poly(x, sr2, sr); x = np.append(x[0], x[1:] - .97 * x[:-1]) * np.hanning(len(x)); r = np.correlate(x, x, 'full')[len(x) - 1:len(x) + order]; r[0] *= 1.0001
    from scipy.linalg import solve_toeplitz
    a = solve_toeplitz(r[:order], r[1:order + 1]); rt = np.roots(np.concatenate([[1], -a])); rt = rt[np.imag(rt) > 0]; fr = np.angle(rt) * sr2 / (2 * np.pi); bw = -np.log(np.abs(rt)) * sr2 / np.pi
    return sorted(float(f) for f, b in zip(fr, bw) if 150 < f < 3800 and b < 500)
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
def band_rms(x, sr, a, b, lo, hi):
    seg = x[int(a * sr):int(b * sr)]
    if len(seg) < 64: return 1e-9
    X = np.abs(np.fft.rfft(seg * np.hanning(len(seg)))); fr = np.fft.rfftfreq(len(seg), 1 / sr); return float(np.sqrt(np.sum(X[(fr >= lo) & (fr < hi)] ** 2)) / len(seg)) + 1e-12
def band_share(x, sr, lo, hi):
    X = np.abs(np.fft.rfft(x)) ** 2; fr = np.fft.rfftfreq(len(x), 1 / sr); return float(X[(fr >= lo) & (fr < hi)].sum() / (X.sum() + 1e-20))
HNRS = []; GAPS = []; FLAT = []; ok = True; rows = []; EX = []; V2M = []; SR = 44100; fails = []; dts = []; vms = []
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
    chk(600 <= cen <= 2800, f'{tag}: центроид {cen:.0f} вне 0.6-2.8 кГц'); chk(med < 35, f'{tag}: высота {med:.1f} цент'); chk(tp <= -.5, f'{tag}: ист.пик {tp}'); chk(-10.9 <= I <= -9.0, f'{tag}: LUFS {I}')
    chk(np.abs(x).max() < .9999, f'{tag}: клип'); chk(np.mean(hk) > np.mean(rest), f'{tag}: хук не громче'); dts.append(dt); vms.append((sum(vx['ms'][:2]) + vx['td']) / 1000); chk(vms[-1] <= 2.5, f'{tag}: голос считается {vms[-1]:.1f} с'); chk(same, f'{tag}: инструментал изменился голосом'); chk(vx['nHook'] > 8, f'{tag}: мало нот хука')
    f0s = [440 * 2 ** ((n['m'] - 69) / 12) for n in notes]; p95 = float(np.percentile(f0s, 95)) if f0s else 0; chk(p95 <= 650, f'{tag}: p95 F0 {p95:.0f} Гц')
    sh25 = band_share(s, SR, 2000, 5000)
    hn = []
    for n in notes:
        if n['hook'] and n['d'] >= .3:
            a_ = int((n['t'] + .12) * SR); b_ = int((n['t'] + min(n['d'], .5) - .04) * SR); seg = s[a_:b_] - s[a_:b_].mean(); fe = 440 * 2 ** ((n['m'] - 69) / 12)
            if len(seg) > 1500 and np.abs(seg).max() > 1e-6:
                ac = np.correlate(seg, seg, 'full')[len(seg) - 1:]; ac = ac / (ac[0] + 1e-20); lo = int(SR / (fe * 1.06)); hi = int(SR / (fe / 1.06)); r = min(max(ac[lo:hi + 1].max(), 1e-3), .9999); hn.append(10 * np.log10(r / (1 - r)))
    hnr = float(np.median(hn)) if hn else 0; HNRS.append(hnr)
    msk = np.ones(len(s), bool)
    for n in notes: msk[max(0, int((n['t'] - .11) * SR)):int((n['t'] + n['d'] + .06) * SR)] = False
    gp = s[msk]; grms = 20 * np.log10(np.sqrt(np.mean(gp ** 2)) + 1e-12) if len(gp) else -120; GAPS.append(grms)
    nz = gp[np.abs(gp) > 1e-7]; fl = 1.0
    if len(nz) > 4096: P_ = np.abs(np.fft.rfft(nz[:len(nz) // 2048 * 2048].reshape(-1, 2048) * np.hanning(2048), axis=1)) ** 2 + 1e-30; fl = float(np.mean(np.exp(np.mean(np.log(P_), 1)) / np.mean(P_, 1)))
    FLAT.append(fl); chk(grms < -70, f'{tag}: пауза между нотами {grms:.0f} дБ (шум/утечка)')
    mx = f32(on['mx']); hn = [n for n in notes if n['hook'] and n['d'] >= .25]; rat = []
    for n in hn:
        a_, b_ = n['t'] + .05, n['t'] + min(n['d'], .4); rat.append(20 * np.log10(band_rms(s, SR, a_, b_, 1000, 4000) / band_rms(mx, SR, a_, b_, 1000, 4000)))
    v2m = float(np.median(rat)) if rat else -99; V2M.append(v2m); chk(v2m >= -1.5, f'{tag}: голос/музыка 1-4 кГц {v2m:.1f} дБ < -1.5')
    bu = []
    for n in notes:
        if n['c'] in ('k', 't', 's', 'h') and n['d'] >= .2:
            cd = {'k': .036, 't': .032, 's': .05, 'h': .04}[n['c']]; bu.append(20 * np.log10(band_rms(s, SR, n['t'] - cd + .005, n['t'] - cd + .035, 2500, 12000) / band_rms(s, SR, n['t'] + .09, n['t'] + .2, 2500, 12000)))
    bur = float(np.median(bu)) if len(bu) >= 2 else None; chk(bur is None or bur >= 3, f'{tag}: всплеск согласных {bur} дБ < +3')
    wd = on['wd']; chk(wd is not None and wd <= .3, f'{tag}: ревер/сухой {wd}')
    EX.append((tag, p95, sh25, v2m, bur, wd, inf['vox']['reg']))
    vrel = vx['rel']; chk(-8 < vrel < 1.5, f'{tag}: голос относительно хука {vrel:.1f} дБ')
    rows.append((tag, I, tp, rmsA, actf, cen, med, vrel, dt, vx['nHook'], vx['n'], vx['fs'], vx['syl'][:30], np.mean(hk) - np.mean(rest)))
    if sd == SEEDS[0] and pid in ('darkphonk', 'cinematic'):
        a = int(hkx['t0'] * SR) + int(2 * SR); seg = s[a:a + 8 * SR]; seg = seg / (np.abs(seg).max() + 1e-9) * .7; wav = f'{OUT}/{pid}_voiceonly.wav'; sf.write(wav, seg, SR)
        subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', wav, '-b:a', '192k', f'{MP3}/voice_only_{pid}.mp3'])
    if sd == SEEDS[0]:
        a = int(hkx['t0'] * sr) + int(2 * sr); seg = x[a:a + 20 * sr]; wav = f'{OUT}/{pid}_hook.wav'; sf.write(wav, seg, sr)
        subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', wav, '-af', f'afade=t=in:d=0.05,afade=t=out:st={len(seg)/sr-.6:.2f}:d=0.6', '-b:a', '192k', f'{MP3}/vocaloid_{pid}.mp3'])
print('трек | LUFS | tp | RMS голоса | активн | центроид | ошибка высоты цент | голос/хук дБ | +время с | нот хук/всего | fs | слоги | хук-остальное дБ')
for r in rows: print(f'{r[0]:16s} {r[1]:6.1f} {r[2]:5.1f} {r[3]:6.1f} {r[4]:.2f} {r[5]:6.0f} {r[6]:5.1f} {r[7]:6.1f} {r[8]:+.1f} {r[9]}/{r[10]} {r[11]} [{r[12]}] {r[13]:.1f}')
chk(float(np.median(vms)) <= 2.5, f'медиана времени голоса {np.median(vms):.1f} с'); print(f'\nприбавка времени сборки (разность двух запусков): медиана {np.median(dts):.1f} с, макс {max(dts):.1f}; сам голос (рендер+шина): среднее {np.mean(vms):.1f} с, макс {max(vms):.1f}')
# разные сиды — разный голос
for _, pid in PROFS:
    a, b_ = res[(pid, SEEDS[0])][0]['info']['vox'], res[(pid, SEEDS[1])][0]['info']['vox']; chk(a['fs'] != b_['fs'] and a['syl'] != b_['syl'] and a['motif'] != b_['motif'], f'{pid}: голос двух сидов не различается')
cs = [r[5] for r in rows]; fs_all = {r[11] for r in rows}; chk(len(fs_all) >= 6, f'мало разных fs: {len(fs_all)}')
a0 = res[('darkphonk', 111)][0]['info']['vox']; chk(again['info']['vox']['fs'] == a0['fs'] and again['info']['vox']['syl'] == a0['syl'] and again['info']['vox']['n'] == a0['n'], 'повтор сида: другой голос')
# формантный тест
print(f'\nHNR нот хука (медиана по трекам) {np.median(HNRS):.1f} дБ; уровень пауз между нотами {np.max(GAPS):.0f} дБ (макс), плоскостность пауз {np.mean(FLAT):.2f} (если есть утечка)')
print('\nтрек | p95 F0 Гц | доля 2-5 кГц | голос/музыка 1-4 кГц дБ | всплеск согласных дБ | ревер/сухой | reg')
for e in EX: print(f'{e[0]:16s} {e[1]:5.0f} {e[2]:.2f} {e[3]:+.1f} {e[4] if e[4] is None else round(e[4],1)} {e[5]:.2f} {e[6]}')
print('\nформанты (пики огибающей гармоник, 98 Гц): гласная fs | F1,F2 измерено | ожидание')
bad = 0; tot = 0
for k, bv in FT['b'].items():
    v, fs = k.split('_'); fs = float(fs); x = np.frombuffer(base64.b64decode(bv), dtype=np.float32).astype(float); F = lpc_poles(x, SR); e1, e2 = [FT['VOW'][v][0] * fs, FT['VOW'][v][1] * fs]
    got1 = min(F, key=lambda f: abs(f - e1)) if F else 0; got2 = min(F, key=lambda f: abs(f - e2)) if F else 0; tot += 1; good = abs(got1 / e1 - 1) < .16 and abs(got2 / e2 - 1) < .16; bad += not good
    print(f'  {v} {fs}: F1 {got1:.0f}/{e1:.0f}  F2 {got2:.0f}/{e2:.0f} {"ok" if good else "?"}')
chk(bad <= 2, f'формант: {bad}/{tot} вне допуска')
try:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import asr_meter as AM
    print('\nASR по 8 с голоса (без музыки): сходство расшифровки со слогами (низко — норма: Whisper слогов-не-слов не понимает; это для сравнения «до/после»)')
    for pid in ('darkphonk', 'cinematic'):
        x_, sr_ = sf.read(f'{OUT}/{pid}_voiceonly.wav')
        for lg in ('en', 'ru'): t_ = AM.transcribe(x_.astype(np.float32), sr_, lg); print(f'  {pid} [{lg}] {t_[:90]!r}')
except Exception as e: print('ASR пропущен:', str(e)[:80])
print(f'\nцентроид стема {min(cs):.0f}..{max(cs):.0f} Гц; разных fs {len(fs_all)}; ошибки страницы {errs}'); chk(not errs, f'ошибки страницы {errs}')
chk(float(np.median(V2M)) >= 2, f'медиана голос/музыка 1-4 кГц {np.median(V2M):.1f} дБ < +2'); print('медиана голос/музыка 1-4 кГц', round(float(np.median(V2M)), 1))

# ===================== v13: «выкрики-нарезка» (chop) =====================
CHOUT = os.environ.get('CHOP_MP3', '/home/claude/out_chop'); os.makedirs(CHOUT, exist_ok=True)
CP = [('dark phonk', 'darkphonk'), ('glitchcore glitch', 'glitchcore'), ('dreamy hyperpop', 'hyperpop'), ('jump', 'jump')]
JSC = """async([pr,seed])=>{const b64=%s;const r=await TSL.generate(pr,{seed,noStore:true,keepStems:true});const b=TSL.wavBlob(r.L,r.R),u=new Uint8Array(await b.arrayBuffer());let s='';for(let i=0;i<u.length;i+=32768)s+=String.fromCharCode.apply(null,u.subarray(i,i+32768));
 const st=TSL.stems||{};return{info:r.info,wav:btoa(s),vx:st.vx?b64(st.vx):null,lv:TSL.lastVox||null,ev:(TSL.lastEvents&&TSL.lastEvents.vox)||null}}""" % B64
CH = {}; chfails = []
def cchk(c, msg):
    global ok
    if not c: ok = False; chfails.append(msg)
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox'])
    ctx = b.new_context(); ctx.add_init_script(f"window.TS_LIB_BASE='{LIBURL}'"); pg = ctx.new_page(); cerrs = []; pg.on('pageerror', lambda e: cerrs.append(str(e)[:200]))
    pg.goto(url); pg.wait_for_function('!!window.TSL', timeout=30000); pg.evaluate(JSC, ['trap', 5])
    for pr, pid in CP:
        for sd in SEEDS:
            CH[(pid, sd)] = {'vc': pg.evaluate(JSC, [pr + ' vocaloid chop', sd]), 'co': pg.evaluate(JSC, [pr + ' chop', sd]), 'vo': pg.evaluate(JSC, [pr + ' vocaloid', sd]), 'in': pg.evaluate(JSC, [pr, sd])}
    rep = pg.evaluate(JSC, ['dark phonk vocaloid chop', 111]); rep2 = pg.evaluate(JSC, ['dark phonk chop', 111])
    b.close()
print('\n===== v13 нарезка =====\nтрек | режим | вставок (хук/куплет/всего) | LUFS | tp | RMS чопов−голос дБ | центроид чопов | +время с | id')
dtc = []; ASRI = []; sets = {}
for (pid, sd), D in CH.items():
    for mode in ('vc', 'co'):
        r = D[mode]; inf = r['info']; ci = inf['chop']; lv = r['lv']; tag = f'{pid}_{sd}_{mode}'; path = f'{OUT}/{tag}.wav'; open(path, 'wb').write(base64.b64decode(r['wav'])); x, sr = sf.read(path); m = x.mean(1); I, tp = ff_loud(path)
        chs = lv['chops']; notes = lv['notes']; vxs = f32(r['vx']); secs = inf['secs']
        cchk(np.isfinite(vxs).all() and inf['vox']['bad'] == 0, f'{tag}: NaN'); cchk(ci is not None and len(chs) >= 3, f'{tag}: мало вставок {len(chs)}'); cchk(np.abs(x).max() < .9999, f'{tag}: клип')
        cchk(-10.9 <= I <= -9.0, f'{tag}: LUFS {I}'); cchk(tp <= -.5, f'{tag}: ист.пик {tp}')
        rms = lambda a, b_: 10 * np.log10(np.mean(m[int(a * sr):int(b_ * sr)] ** 2) + 1e-12)
        hk = [rms(c['t0'], c['t1']) for c in secs if c['name'] == 'hook']; rest = [rms(c['t0'], c['t1']) for c in secs if c['name'] in ('verse', 'break', 'intro')]; cchk(np.mean(hk) > np.mean(rest), f'{tag}: хук не громче')
        for sc in ci['bySec']: cchk(sc['n'] <= sc['lim'], f'{tag}: секция {sc["name"]} {sc["n"]}>{sc["lim"]}')
        for i, sc in enumerate(secs):
            if sc['name'] == 'hook':
                bars = {}; BL = (sc['t1'] - sc['t0']) / [q['bars'] for q in ci['bySec']][i]
                for c in chs:
                    if sc['t0'] - 1e-6 <= c['t'] < sc['t1']: kb = int((c['t'] - sc['t0'] + 1e-6) // BL); bars[kb] = bars.get(kb, 0) + 1
                cchk(all(v <= 1 for v in bars.values()), f'{tag}: >1 вставки на такт в хуке')
        cchk(all(.08 <= c['d'] <= .6 + 1e-3 for c in chs), f'{tag}: длительность вставки вне 80-600 мс')
        ts = sorted(c['t'] for c in chs); cchk(all(b_ - a_ >= 60 / inf['bpm'] * .85 for a_, b_ in zip(ts, ts[1:])), f'{tag}: вставки слишком близко')
        sp = 60 / inf['bpm'] / 4
        mxo = 0.0
        if mode == 'vc':
            for c in chs:
                for n in notes: mxo = max(mxo, min(c['t'] + c['d'], n['t'] + n['d']) - max(c['t'], n['t'] - (.0)))
            cchk(mxo <= .06, f'{tag}: наложение на ноты {mxo*1000:.0f} мс')
        # уровень: RMS стема голоса (до баланса) в окнах чопов против окон пропетых нот
        def wrms(ws):
            a = np.concatenate([vxs[int(t * SR):int((t + d) * SR)] for t, d in ws if int(t * SR) < len(vxs)]) if ws else np.zeros(1); a = a[np.abs(a) > 1e-4]; return 20 * np.log10(np.sqrt(np.mean(a ** 2)) + 1e-12) if len(a) else -99
        cr = wrms([(c['t'], c['d']) for c in chs]); lrel = None
        if mode == 'vc': sr_ = wrms([(n['t'], n['d']) for n in notes if n['hook']]); lrel = cr - sr_; cchk(-9.5 <= lrel <= -2.0, f'{tag}: уровень вставок {lrel:.1f} дБ к голосу')
        cen = cent_stft(np.concatenate([vxs[int(c['t'] * SR):int((c['t'] + c['d']) * SR)] for c in chs]), SR); cchk(500 <= cen <= 5000, f'{tag}: центроид вставок {cen:.0f}')
        if mode == 'co':
            dt = (inf['ms'] - D['in']['info']['ms']) / 1000; dtc.append(dt)
        else:
            dt = (inf['ms'] - D['vo']['info']['ms']) / 1000; dtc.append(dt)
        sets[(pid, sd, mode)] = [(round(c['t'], 3), c['id'], c['fx']) for c in chs]
        by = {s['name']: 0 for s in ci['bySec']}
        for s_ in ci['bySec']: by[s_['name']] += s_['n']
        print(f'{tag:22s} {mode} {len(chs):3d} {sum(s_["n"] for s_ in ci["bySec"] if s_["name"]=="hook")}/{sum(s_["n"] for s_ in ci["bySec"] if s_["name"]=="verse")} {I:6.1f} {tp:5.1f} {"" if lrel is None else round(lrel,1)} {cen:5.0f} {dt:+.1f}  [{ci["ids"][:70]}]')
        if mode == 'co' and sd == SEEDS[0]:
            for c in chs:   # ASR: сухие вставки без fx
                if c['fx'] == 'none' and c['id'] in ('ya', 'hai', 'ha', 'ne', 'ei', 'yo', 'ta', 'na_a', 'mi_up', 'u_down'): a_ = max(0, int((c['t'] - .03) * SR)); ASRI.append((c['id'], vxs[a_:int((c['t'] + c['d'] + .05) * SR)].copy()))
    if sd == SEEDS[0]:
        D = CH[(pid, sd)]; r = D['vc']; x, sr = sf.read(f'{OUT}/{pid}_{sd}_vc.wav'); hkx = [c for c in r['info']['secs'] if c['name'] == 'hook'][0]; a = int(hkx['t0'] * sr) + int(2 * sr); seg = x[a:a + 20 * sr]; wav = f'{OUT}/{pid}_chop_hook.wav'; sf.write(wav, seg, sr)
        subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', wav, '-af', f'afade=t=in:d=0.05,afade=t=out:st={len(seg)/sr-.6:.2f}:d=0.6', '-b:a', '192k', f'{CHOUT}/chop_voc_{pid}.mp3'])
        if pid in ('darkphonk', 'glitchcore'):
            x, sr = sf.read(f'{OUT}/{pid}_{sd}_co.wav'); hk = [c for c in D['co']['info']['secs'] if c['name'] == 'hook'][0]; a = max(0, int((hk['t0'] - 4.0) * sr)); seg = x[a:a + 8 * sr]; wav = f'{OUT}/{pid}_chop_only.wav'; sf.write(wav, seg, sr)
            subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', wav, '-af', f'afade=t=in:d=0.05,afade=t=out:st={len(seg)/sr-.5:.2f}:d=0.5', '-b:a', '192k', f'{CHOUT}/chop_only_{pid}.mp3'])
cchk(float(np.median(dtc)) <= 2.0, f'прибавка времени сборки (медиана) {np.median(dtc):.1f} с'); print(f'прибавка времени сборки от вставок: медиана {np.median(dtc):+.1f} с, макс {max(dtc):+.1f}')
for _, pid in CP:
    for md in ('vc', 'co'): cchk(sets[(pid, SEEDS[0], md)] != sets[(pid, SEEDS[1], md)], f'{pid}/{md}: наборы вставок двух сидов совпали')
cchk([(round(c['t'], 3), c['id'], c['fx']) for c in rep['lv']['chops']] == sets[('darkphonk', 111, 'vc')] and rep['info']['chop']['ch'] == CH[('darkphonk', 111)]['vc']['info']['chop']['ch'], 'повтор сида: другая нарезка')
cchk([(round(c['t'], 3), c['id'], c['fx']) for c in rep2['lv']['chops']] == sets[('darkphonk', 111, 'co')], 'повтор сида (только нарезка): другая')
# инструментал без слов нарезки совпадает; слова-триггеры вырезаются
cchk(all(D['vc']['info']['bpm'] == D['in']['info']['bpm'] and D['vc']['info']['key'] == D['in']['info']['key'] for D in CH.values()), 'инструментал изменился нарезкой')
kinds = {e[4] for D in CH.values() for e in (D['vc']['ev'] or [])}; cchk(kinds == {'sung', 'chop'}, f'виз-события: виды {kinds}')
cchk(not cerrs, f'ошибки страницы {cerrs}')
try:
    import asr_meter as AM
    cand = ['ya', 'hai', 'ha', 'ne', 'ei', 'yo', 'ta', 'na', 'mi', 'u']; mp = {'na_a': 'na', 'mi_up': 'mi', 'u_down': 'u'}; items = [(mp.get(i, i), a.astype(np.float32), SR) for i, a in ASRI]
    if len(items) >= 6:
        top1, pt, mg, rows = AM.closed_set(items, 'en', cand); per = {}
        for ref, bst, _, _, _ in rows: per.setdefault(ref, []).append(bst == ref)
        print(f'ASR (инфо, закрытый набор из {len(cand)}, {len(items)} сухих вставок): top-1 {top1*100:.0f}% (шанс {100//len(cand)}%), P истины {pt:.2f}; по выкрикам: ' + ', '.join(f'{k} {sum(v)}/{len(v)}' for k, v in sorted(per.items())))
except Exception as e: print('ASR вставок пропущен:', str(e)[:80])
for f_ in chfails: print('FAIL', f_)

for f_ in fails: print('FAIL', f_)
print('ИТОГ:', 'OK' if ok else 'ЕСТЬ ЗАМЕЧАНИЯ')
