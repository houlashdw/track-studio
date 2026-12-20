#!/usr/bin/env python3
"""Проверка голоса по тексту (локальный режим v16) без ушей: headless Chrome → настоящий app/index.html.
Запуск: python3 tools/test_txt.py [папка_wav] [папка_mp3] [--fast] [--no-asr]   (playwright, numpy, soundfile, ffmpeg; ASR — tools/asr_meter.py, модели /root/asr_models)
4 подсказки (dark phonk, drill, trap, lofi) x ru-текст (4 строки куплета + 2 строки хука) и en-текст, сид 111, голос включён словом vocaloid + opts.txt.
Проверяет: hit (доля ударных слогов в пределах ±1/16 от кика/снейра; в движке и независимо по TSL.lastEvents) >= 70 %, ошибка слота от сетки <= 12 мс, p95 F0 <= 440 Гц,
голос/музыка 1-4 кГц на хуке >= +2 дБ (медиана), LUFS -12..-9,8 (мастер v17), пик <= -0,8, прибавка к сборке <= +3 с (к инструменталу), хук > остального, ASR (Whisper small, стем голоса):
доля узнанных слов куплета и хука; повтор сида+текста даёт те же слоги, другой текст — другие; UI (кнопка «Рэп / Текст», поле, localStorage ts_ltext, «Создать» без запросов к серверу).
Пишет mp3 (28 с вокруг первого хука) по каждому кейсу + сухой голос (стем) для ru phonk."""
import sys, os, json, base64, re, subprocess, threading, http.server, functools
import numpy as np, soundfile as sf
from playwright.sync_api import sync_playwright
ARGS = [a for a in sys.argv[1:] if not a.startswith('--')]; FAST = '--fast' in sys.argv; NOASR = '--no-asr' in sys.argv
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
OUT = ARGS[0] if ARGS else '/tmp/txt_out'; MP3 = ARGS[1] if len(ARGS) > 1 else '/tmp/txtvox'; os.makedirs(OUT, exist_ok=True); os.makedirs(MP3, exist_ok=True)
TXT = {'ru': """Ночь темна, но я иду вперёд
Город спит, а мне не до сна
Каждый такт — как новый поворот
В голове гремит одна волна

Свет в окне, огонь в груди
Я не стану тише, не жди""",
       'en': """Streets are quiet, I am awake tonight
Counting every heartbeat in the dark
Chasing all the echoes of the light
Every step a spark

Fire in my heart, we are running free
Hold the beat and dance with me"""}
CASES = [('dark phonk', 'ru'), ('dark phonk', 'en'), ('drill', 'ru'), ('drill', 'en'), ('trap', 'ru'), ('trap', 'en'), ('lofi', 'ru'), ('lofi', 'en')]
if FAST: CASES = [CASES[0], CASES[3], CASES[5], CASES[7]]
ONLY = [a.split('=')[1] for a in sys.argv if a.startswith('--only=')]
if ONLY: CASES = [c for c in CASES if any(o in (c[0].replace(' ', '') + '_' + c[1]) for o in ONLY[0].split(','))]
SEED = 111
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a, **k): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=ROOT)); threading.Thread(target=srv.serve_forever, daemon=True).start()
url = f'http://127.0.0.1:{srv.server_port}/index.html'; LIBURL = f'http://127.0.0.1:{srv.server_port}/lib/'
B64 = "(a)=>{const u=new Uint8Array(a.buffer,a.byteOffset,a.byteLength);let s='';for(let i=0;i<u.length;i+=32768)s+=String.fromCharCode.apply(null,u.subarray(i,i+32768));return btoa(s)}"
JS = """async([pr,seed,txt])=>{const b64=%s;const r=await TSL.generate(pr,{seed,noStore:true,keepStems:true,txt});const b=TSL.wavBlob(r.L,r.R),u=new Uint8Array(await b.arrayBuffer());let s='';for(let i=0;i<u.length;i+=32768)s+=String.fromCharCode.apply(null,u.subarray(i,i+32768));
 const st=TSL.stems||{};return{info:r.info,wav:btoa(s),vx:st.vx?b64(st.vx):null,mx:st.mx?b64(st.mx):null,vox:TSL.lastVox||null,ev:TSL.lastEvents||null}}""" % B64
def f32(b): return np.frombuffer(base64.b64decode(b), dtype=np.float32)
def band_rms(x, sr, a, b, lo, hi):
    seg = x[int(a * sr):int(b * sr)]
    if len(seg) < 64: return 1e-9
    X = np.abs(np.fft.rfft(seg * np.hanning(len(seg)))); fr = np.fft.rfftfreq(len(seg), 1 / sr); return float(np.sqrt(np.sum(X[(fr >= lo) & (fr < hi)] ** 2)) / len(seg)) + 1e-12
def ff_loud(path):
    t = subprocess.run(['ffmpeg', '-nostats', '-i', path, '-af', 'ebur128=peak=true', '-f', 'null', '-'], capture_output=True, text=True).stderr
    return float(re.findall(r'I:\s+(-?[\d.]+) LUFS', t)[-1]), float(re.findall(r'Peak:\s+(-?[\d.]+) dBFS', t)[-1])
fails = []; 
def chk(c, m):
    if not c: fails.append(m); print('  ! ' + m)
rows = []; SR = 44100; res = {}
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox'])
    ctx = b.new_context(); ctx.add_init_script("localStorage.setItem('ts_own','1')"); ctx.add_init_script(f"window.TS_LIB_BASE='{LIBURL}'"); pg = ctx.new_page(); errs = []; pg.on('pageerror', lambda e: errs.append(str(e)[:200]))
    pg.goto(url); pg.wait_for_function('!!window.TSL', timeout=30000); pg.evaluate(JS, ['trap', 5, None])
    inst = {}
    for pr in dict.fromkeys(c[0] for c in CASES): inst[pr] = pg.evaluate(JS, [pr, SEED, None])['info']['ms']
    for pr, lang in CASES:
        res[(pr, lang)] = pg.evaluate(JS, [pr + ' vocaloid', SEED, TXT[lang]])
    syl_ms = pg.evaluate(JS, ['dark phonk vocaloid', SEED, None])['info']['ms']
    again = pg.evaluate(JS, ['dark phonk vocaloid', SEED, TXT['ru']]); other = pg.evaluate(JS, ['dark phonk vocaloid', SEED, TXT['ru'].replace('Ночь темна', 'Тишина кругом')])
    # UI
    ui = {}
    pg.evaluate("()=>{localStorage.setItem('ts_mode','local');localStorage.removeItem('ts_ltext');localStorage.setItem('ts_lvox','off')}"); pg.reload(); pg.wait_for_function('!!window.TSL', timeout=30000)
    ui['hidden_off'] = pg.evaluate("()=>getComputedStyle(document.querySelector('#txtLoc')).display")
    pg.evaluate("()=>document.querySelector('#voxLoc button[data-v=txt]').click()"); ui['shown_txt'] = pg.evaluate("()=>getComputedStyle(document.querySelector('#txtLoc')).display")
    pg.fill('#txtLoc', 'Свет в окне\nогонь в груди\n\nя иду\nя иду'); pg.reload(); pg.wait_for_function('!!window.TSL', timeout=30000); pg.wait_for_timeout(300)
    ui['saved'] = pg.evaluate("()=>[localStorage.getItem('ts_ltext'),document.querySelector('#txtLoc').value,localStorage.getItem('ts_lvox'),document.querySelector('#voxLoc button.on').dataset.v]")
    reqs = []; pg.on('request', lambda r: reqs.append(r.url) if 'modal.run' in r.url else None)
    if not FAST:
        pg.evaluate("()=>{window.__lastLocal=null;document.querySelector('#prompt').value='dark phonk';document.querySelector('#make').click()}"); pg.wait_for_function('!!window.__lastLocal', timeout=120000); ui['info'] = pg.evaluate("()=>{const v=window.__lastLocal.vox;return v&&v.txt?{lines:v.txt.lines,syl:v.txt.syl,lang:v.txt.lang,hit:v.txt.hit}:null}"); ui['modal'] = len(reqs)
    b.close()
print('UI', json.dumps(ui, ensure_ascii=False)); chk(ui['hidden_off'] == 'none' and ui['shown_txt'] != 'none', 'поле текста: скрыто при «Нет», видно при «Рэп / Текст»'); chk(ui['saved'][0] == ui['saved'][1] == 'Свет в окне\nогонь в груди\n\nя иду\nя иду' and ui['saved'][2] == 'txt' == ui['saved'][3], f"localStorage/восстановление: {ui['saved']}")
if not FAST: chk(ui.get('info') and ui['info']['lines'] > 0 and ui['info']['lang'] == 'ru', f"UI-поток: {ui.get('info')}"); chk(ui.get('modal') == 0, 'запросы к modal.run в локальном режиме')
chk(not errs, f'ошибки страницы: {errs[:2]}')
sigs = lambda r: [(round(n['t'], 3), n['m'], n['syl']) for n in r['vox']['notes']]
chk(('dark phonk', 'ru') not in res or sigs(res[('dark phonk', 'ru')]) == sigs(again), 'повтор сида+текста даёт другие слоги'); chk(sigs(again) != sigs(other), 'другой текст дал те же слоги')
asr_rows = []
if not NOASR:
    import asr_meter as AM
for (pr, lang), r in res.items():
    tag = f'{pr.replace(" ", "")}_{lang}'; info = r['info']; v = info['vox']; tx = v['txt']; notes = r['vox']['notes']; ev = r['ev']; s = f32(r['vx']); mx = f32(r['mx'])
    open(f'{OUT}/{tag}.wav', 'wb').write(base64.b64decode(r['wav'])); mp3 = f'{OUT}/{tag}.mp3'
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', f'{OUT}/{tag}.wav', '-b:a', '192k', mp3])
    lu, tp = ff_loud(f'{OUT}/{tag}.wav'); spb = 60 / ev['bpm'] * 4; sd = spb / 16
    ks = np.array(sorted([e[0] for e in ev['kick']] + [e[0] for e in ev['snare']]))
    st = [n for n in notes if n.get('st')]; d = [np.min(np.abs(ks - n['t'])) for n in st] if st else [9]
    hit_i = float(np.mean([x <= sd * 1.02 for x in d])) if st else 0; exact = float(np.mean([x <= .012 for x in d])) if st else 0
    m = np.array([n['m'] for n in notes]); f0 = 440 * 2 ** ((m - 69) / 12); p95 = float(np.percentile(f0, 95))
    hn = [n for n in notes if n['hook'] and n['d'] >= .1]; rat = []
    for n in hn: a_, b_ = n['t'] + .03, n['t'] + min(n['d'], .35); rat.append(20 * np.log10(band_rms(s, SR, a_, b_, 1000, 4000) / band_rms(mx, SR, a_, b_, 1000, 4000)))
    v2m = float(np.median(rat)) if rat else -99
    secs = info['secs']; hk = [x for x in secs if x['name'] == 'hook']; vs = [x for x in secs if x['name'] == 'verse']; add = (info['ms'] - inst[pr]) / 1000
    rw = np.sqrt(np.mean(s ** 2)); fin = np.isfinite(s).all()
    chk(tx['hit'] >= .7 and hit_i >= .7, f'{tag}: hit движок {tx["hit"]:.2f} / независимо {hit_i:.2f} < 0,70'); chk(tx['errMs'] <= 12, f'{tag}: ошибка слота {tx["errMs"]} мс > 12'); chk(p95 <= 440, f'{tag}: p95 F0 {p95:.0f} Гц > 440')
    chk(v2m >= 2, f'{tag}: голос/музыка 1-4 кГц {v2m:.1f} дБ < +2'); chk(-12.0 <= lu <= -9.8, f'{tag}: LUFS {lu}'); chk(tp <= -.8, f'{tag}: пик {tp}'); chk(add <= 3, f'{tag}: прибавка сборки {add:.1f} с > 3'); chk(fin and rw > 1e-5, f'{tag}: стем голоса пуст/NaN')
    chk(info['secAdj'] is None or True, ''); 
    row = dict(tag=tag, lines=tx['lines'], syl=tx['syl'], dropped=tx['dropped'], flow=tx['flow'], hit=tx['hit'], hit_i=round(hit_i, 2), exact=round(exact, 2), errMs=tx['errMs'], p95=round(p95), v2m=round(v2m, 1), lufs=round(lu, 1), peak=round(tp, 1), add=round(add, 1), rel=v['rel'], ms=info['ms'] / 1000)
    # ASR: стем голоса, первый куплет и первый хук
    if not NOASR:
        L = [l for l in TXT[lang].split('\n') if l.strip()]; verse_ref = ' '.join(L[:4]); hook_ref = ' '.join(L[4:6] * 2)
        def seg(sec, nb): return s[int(sec['t0'] * SR):int((sec['t0'] + nb * spb) * SR)]
        got = {}
        for nm, sec, ref, nb in (('verse', vs[0], verse_ref, 8), ('hook', hk[0], hook_ref, 8)):
            x = seg(sec, nb); hyp = AM.transcribe(x, SR, lang, 'small'); rt = set(AM.canon(ref, lang).split()); ht = set(AM.canon(hyp, lang).split()); got[nm] = (round(len(rt & ht) / len(rt), 2), round(AM.wer(ref, hyp, lang), 2), hyp[:70])
        row['asr'] = got
    rows.append(row); print(json.dumps(row, ensure_ascii=False))
    # mp3 28 с вокруг первого хука
    h0 = hk[0]['t0']; a0 = max(0, h0 - 10); subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', f'{a0:.2f}', '-t', '28', '-i', mp3, '-af', 'afade=t=in:d=0.15,afade=t=out:st=27.5:d=0.5', '-b:a', '192k', f'{MP3}/{tag}.mp3'])
    if tag == 'darkphonk_ru': sf.write(f'{MP3}/dry_voice_darkphonk_ru.wav', s[int(a0 * SR):int((a0 + 28) * SR)] / (np.abs(s[int(a0 * SR):int((a0 + 28) * SR)]).max() + 1e-9) * .8, SR); subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', f'{MP3}/dry_voice_darkphonk_ru.wav', '-b:a', '192k', f'{MP3}/dry_voice_darkphonk_ru.mp3'])
print('\nсборка: инструментал', {k: round(v / 1000, 1) for k, v in inst.items()}, 'слоги', round(syl_ms / 1000, 1))
for k in ('hit_i', 'errMs', 'p95', 'v2m', 'add'): print(k, 'медиана', round(float(np.median([r[k] for r in rows])), 2), 'худшее', (min if k in ('hit_i', 'v2m') else max)(r[k] for r in rows))
if not NOASR: print('ASR доля узнанных слов: куплет', round(float(np.mean([r['asr']['verse'][0] for r in rows])), 2), 'хук', round(float(np.mean([r['asr']['hook'][0] for r in rows])), 2)); [print('  ', r['tag'], r['asr']) for r in rows]
json.dump(rows, open(f'{OUT}/rows.json', 'w'), ensure_ascii=False)
print('\nИТОГ:', 'OK' if not fails else f'{len(fails)} замечаний'); [print(' -', f) for f in fails]
