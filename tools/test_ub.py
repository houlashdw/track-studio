#!/usr/bin/env python3
"""Проверка «Моего банка» (v29): python3 tools/test_ub.py OUT_DIR [--bank bank.zip] [--synth] [--seeds 101,202,...] [--prompts "a|b"] [--mp3 DIR]
--synth: тестовый банк из синтетических лупов (tools/ub_synth_bank.py): подгонка темпа/тона, уровни, время; --bank: реальный банк из файла (импорт через input#ubFile).
Без банка: побитовое сравнение с предыдущим коммитом (git HEAD:app/index.html) — поведение не должно меняться."""
import sys, os, json, base64, re, subprocess, threading, http.server, functools, tempfile, shutil, io, wave, time
import numpy as np
from playwright.sync_api import sync_playwright
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..', 'app')
a = sys.argv[1:]; OUT = a[0] if a else '/tmp/ub_out'; os.makedirs(OUT, exist_ok=True)
def opt(n, d=None): return a[a.index(n) + 1] if n in a else d
BANK = opt('--bank'); SYNTH = '--synth' in a; SEEDS = [int(x) for x in opt('--seeds', '101,202,303').split(',')]; PROMPTS = opt('--prompts', 'trap|dark phonk|soft piano lofi').split('|'); MP3 = opt('--mp3'); BASE = opt('--base', 'HEAD'); UBL = opt('--ubl', 'norm')
def serve(d):
    class Q(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *x, **k): pass
    s = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=d)); threading.Thread(target=s.serve_forever, daemon=True).start(); return s
S1 = serve(ROOT); U1 = f'http://127.0.0.1:{S1.server_port}/index.html'; LIB1 = f'http://127.0.0.1:{S1.server_port}/lib/'
OLD = tempfile.mkdtemp(); 
for n in os.listdir(ROOT):
    if n != 'index.html': os.symlink(os.path.abspath(os.path.join(ROOT, n)), os.path.join(OLD, n))
open(os.path.join(OLD, 'index.html'), 'wb').write(subprocess.run(['git', '-C', HERE, 'show', f'{BASE}:app/index.html'], capture_output=True, check=True).stdout)
S2 = serve(OLD); U2 = f'http://127.0.0.1:{S2.server_port}/index.html'
JS = """async([pr,seed,ub,keep,ubl])=>{const B64=(u)=>{let s='';for(let i=0;i<u.length;i+=32768)s+=String.fromCharCode.apply(null,u.subarray(i,i+32768));return btoa(s)};TSL.lastUB=null;const r=await TSL.generate(pr,{seed,noStore:true,ub,keepStems:keep,ubl:ubl||'norm'});const b=TSL.wavBlob(r.L,r.R),u=new Uint8Array(await b.arrayBuffer());let s='';for(let i=0;i<u.length;i+=32768)s+=String.fromCharCode.apply(null,u.subarray(i,i+32768));
 const lu=keep&&TSL.lastUB?TSL.lastUB.map(x=>({k:x.k,role:x.role,id:x.id,t:x.t,rho:x.rho,b64:B64(new Uint8Array(new Float32Array(x.lay.filter((_,i)=>i%2===0)).buffer))})):null;
 return{info:r.info,b64:btoa(s),lu}}"""
def wav(b64):
    w = wave.open(io.BytesIO(base64.b64decode(b64))); n = w.getnframes(); x = np.frombuffer(w.readframes(n), '<i2').astype('f4').reshape(-1, w.getnchannels()) / 32768; return x, w.getframerate()
def loud(path):
    t = subprocess.run(['ffmpeg', '-nostats', '-i', path, '-af', 'ebur128=peak=true', '-f', 'null', '-'], capture_output=True, text=True).stderr
    return float(re.findall(r'I:\s+(-?[\d.]+) LUFS', t)[-1]), float(re.findall(r'Peak:\s+(-?[\d.]+) dBFS', t)[-1])
def feat(x, sr):
    m = x.mean(1); n = 4096; fr = np.fft.rfftfreq(n, 1 / sr); S = []
    for i in range(0, len(m) - n, n * 2): S.append(np.abs(np.fft.rfft(m[i:i + n] * np.hanning(n))) ** 2)
    S = np.mean(S, 0); cen = float((S * fr).sum() / S.sum()); e = np.logspace(1.5, 4.3, 17); lm = np.array([S[(fr >= e[j]) & (fr < e[j + 1])].sum() for j in range(16)]); lm = np.log(lm / lm.sum() + 1e-9)
    # плоскостность и «разнообразие» по времени: разброс центроида кадров
    cs = []
    for i in range(0, len(m) - n, n * 4):
        s = np.abs(np.fft.rfft(m[i:i + n] * np.hanning(n))) ** 2; cs.append((s * fr).sum() / (s.sum() + 1e-12))
    return cen, lm, float(np.std(cs))
def pcs(y, sr):   # доминирующий класс высоты слоя m1 (по хроме 80–2000 Гц)
    n = 8192; fr = np.fft.rfftfreq(n, 1 / sr); ch = np.zeros(12); k = (fr > 80) & (fr < 2000)
    for i in range(0, len(y) - n, n): S = np.abs(np.fft.rfft(y[i:i + n] * np.hanning(n))); ch += np.bincount((np.round(12 * np.log2(fr[k] / 261.6256)) % 12).astype(int), weights=S[k], minlength=12)
    return ch / (ch.sum() + 1e-9)
ok = True; R = {}; BI = {}
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox'])
    def newpage(url):
        c = b.new_context(); c.add_init_script(f"window.TS_LIB_BASE='{url.rsplit('/', 1)[0]}/lib/'"); pg = c.new_page(); pg.on('pageerror', lambda e: print('PAGE ERROR', str(e)[:200])); pg.goto(url); pg.wait_for_function('!!window.TSL', timeout=30000); return pg
    # 1) без банка: HEAD vs новый — побитово
    pn, po = newpage(U1), newpage(U2); same = 0; tot = 0; tn = []; to = []
    for pr in PROMPTS[:2]:
        for sd in SEEDS[:2]:
            rn = pn.evaluate(JS, [pr, sd, True, False]); ro = po.evaluate(JS, [pr, sd, True, False]); tot += 1; same += rn['b64'] == ro['b64']; tn.append(rn['info']['ms']); to.append(ro['info']['ms'])
            if rn['b64'] != ro['b64']: xn, _ = wav(rn['b64']); xo, _ = wav(ro['b64']); print('  отличие без банка', pr, sd, 'длины', len(xn), len(xo), 'макс.разн.', float(np.abs(xn[:min(len(xn), len(xo))] - xo[:min(len(xn), len(xo))]).max()) if len(xn) and len(xo) else '-')
    pq = newpage(U2); rq = pq.evaluate(JS, [PROMPTS[0], SEEDS[0], True, False]); ro0 = po.evaluate(JS, [PROMPTS[0], SEEDS[0], True, False]); R['baseline_old_vs_old_identical'] = rq['b64'] == ro0['b64']; print('контроль: старый vs старый (две страницы) побитово равны:', R['baseline_old_vs_old_identical'])
    R['nobank_identical'] = f'{same}/{tot}'; R['nobank_ms_new/old'] = [int(np.mean(tn)), int(np.mean(to))]; print('без банка: побитово одинаково', same, 'из', tot, '| сборка, мс (новый/старый):', int(np.mean(tn)), int(np.mean(to))); ok &= same == tot
    # 2) ubFit: длина, высота, темп
    t = pn.evaluate("""()=>{const SR=44100,res=[];for(const [f,rho,sh] of [[220,1.05,0],[220,.95,1.5],[330,1,-2.4],[220,1.07,2.9]]){const Lt=Math.round(4*(240/140)*SR),n=Math.round(Lt*rho*1.0),x=new Float32Array(n);for(let i=0;i<n;i++)x[i]=Math.sin(6.2831853*f*i/SR);const y=TSL.ubFit(x,rho,sh,Lt);let c=0,pr=0;for(let i=2048;i<Lt-2048;i++){if(y[i-1]<=0&&y[i]>0){c++;pr=i}}let first=-1,cc=0;for(let i=2048;i<Lt-2048;i++){if(y[i-1]<=0&&y[i]>0){if(first<0)first=i;cc++;pr=i}}const fq=(cc-1)*SR/(pr-first);res.push({f,rho,sh,len:y.length,Lt,semi:+(12*Math.log2(fq/f)).toFixed(2),want:+(12*Math.log2(rho)+sh).toFixed(2)})}return res}""")
    for r in t: ok &= r['len'] == r['Lt'] and abs(r['semi'] - r['want']) < .25
    print('ubFit (длина/высота):', t); R['ubfit'] = t
    # 3) синтетический / реальный банк
    bank = BANK
    if SYNTH:
        d = tempfile.mkdtemp(); subprocess.run([sys.executable, os.path.join(HERE, 'ub_synth_bank.py'), d, '60', '14'], check=True, capture_output=True); bank = os.path.join(d, 'bank.zip'); BI = {i['id']: i for i in json.load(open(os.path.join(d, 'bank.json')))['items']}
    if bank:
        pb = newpage(U1); pb.set_input_files('#ubFile', bank); pb.wait_for_function("document.querySelector('#ubSt').textContent.includes('Импортировано')", timeout=120000)
        print('импорт:', pb.evaluate("document.querySelector('#ubSt').textContent")); nreq = []
        pb.on('request', lambda rq: nreq.append(rq.url) if not rq.url.startswith(('http://127.0.0.1', 'data:', 'blob:')) else None)
        rows = []; allb = []
        for pr in PROMPTS:
            for sd in SEEDS:
                t0 = time.time(); r = pb.evaluate(JS, [pr, sd, True, bool(SYNTH), UBL]); name = f'{pr.replace(" ", "-")}_{sd}'; x, sr = wav(r['b64']); open(f'{OUT}/{name}.wav', 'wb').write(base64.b64decode(r['b64']))
                ro_ = pn.evaluate(JS, [pr, sd, True, False]); xo, _ = wav(ro_['b64']); open(f'{OUT}/{name}_base.wav', 'wb').write(base64.b64decode(ro_['b64']))
                lu, tp = loud(f'{OUT}/{name}.wav'); lub, tpb = loud(f'{OUT}/{name}_base.wav'); cen, lm, sp = feat(x, sr); ceb, lmb, spb_ = feat(xo, sr); ub = r['info'].get('ub') or {}; bpm = r['info']['bpm'] if 'bpm' in r['info'] else None
                row = dict(name=name, used=ub.get('used'), layers=[(l['id'], l['k'], l['nb'], l['rho'], l['t'], l['mem']) for l in (ub.get('layers') or [])], ms=r['info']['ms'], ms_base=ro_['info']['ms'], lufs=lu, tp=tp, lufs_base=lub, cen=int(cen), cen_base=int(ceb), clip=int((np.abs(x) > .999).sum()), err=ub.get('err'), ub_ms=(ub.get('ms') or 0) + (ub.get('mix_ms') or 0), line_has=('банк:' in r['info']['line']))
                if r.get('lu') and SYNTH:   # проверка подгонки: тон и темп слоя m1
                    for L in r['lu']:
                        if L['k'] != 'm1': continue
                        y = np.frombuffer(base64.b64decode(L['b64']), '<f4'); sr2 = sr / 2; ch = pcs(y, sr2); it = [i for i in ub['layers'] if i['id'] == L['id']][0]
                        sc = {(ub['root'] + v) % 12 for v in ub['scale']}; w_in = float(sum(ch[i] for i in sc) / ch.sum()); row['m1_pcs'] = [int(i) for i in np.argsort(-ch)[:4]]; row['m1_in_scale_w'] = round(w_in, 2); row['m1_in_scale'] = w_in >= .5
                        it0 = BI[L['id']]; ex = {(['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'].index(it0['key']) + L['t'] + {'minor': [0, 2, 3, 5, 7, 8, 10], 'major': [0, 2, 4, 5, 7, 9, 11]}[it0['mode']][d]) % 12 for d in (0, 2, 4, 1)}; row['m1_expected_pcs'] = sorted(ex); row['m1_match'] = len(ex & set(int(i) for i in np.argsort(-ch)[:4])); row['m1_ok_pitch'] = row['m1_match'] >= 3; row['m1_t'] = L['t']
                n_ = min(len(x), len(xo)); a_ = x[:n_].mean(1)[::2]; b_ = xo[:n_].mean(1)[::2]   # нуль-тест на 22 кГц моно
                row['rel_diff_db'] = round(float(20 * np.log10(np.sqrt(np.mean((a_ - b_) ** 2)) / (np.sqrt(np.mean(b_ ** 2)) + 1e-12) + 1e-12)), 1); row['corr'] = round(float(np.corrcoef(a_, b_)[0, 1]), 3)
                g_ = float(np.dot(a_, b_) / (np.dot(a_, a_) + 1e-12)); row['rel_diff_gm_db'] = round(float(20 * np.log10(np.sqrt(np.mean((g_ * a_ - b_) ** 2)) / (np.sqrt(np.mean(b_ ** 2)) + 1e-12) + 1e-12)), 1)   # после подгонки общего усиления
                from scipy.signal import butter, sosfilt
                sos_ = butter(4, 150, 'hp', fs=sr // 2, output='sos'); ah_ = sosfilt(sos_, a_); bh_ = sosfilt(sos_, b_)   # то же, но выше 150 Гц (бас вне зоны лупов)
                row['rel_diff_hp150_db'] = round(float(20 * np.log10(np.sqrt(np.mean((ah_ - bh_) ** 2)) / (np.sqrt(np.mean(bh_ ** 2)) + 1e-12) + 1e-12)), 1); row['corr_hp150'] = round(float(np.corrcoef(ah_, bh_)[0, 1]), 3)
                row['mode'] = ub.get('mode'); row['mel_layers'] = sum(1 for l in (ub.get('layers') or []) if l['role'] == 'mel'); row['nfound'] = ub.get('nfound')
                rows.append(row); allb.append((lm, lmb, cen, ceb, sp, spb_)); print(json.dumps(row, ensure_ascii=False))
                if MP3: os.makedirs(MP3, exist_ok=True); subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', f'{OUT}/{name}.wav', '-b:a', '192k', f'{MP3}/{name}.mp3'])
        R['rows'] = rows; R['external_requests'] = nreq[:5]; print('внешние запросы при сборке:', len(nreq))
        dt = [r['ms'] - r['ms_base'] for r in rows]; R['dt_ms'] = dict(mean=int(np.mean(dt)), max=int(np.max(dt))); print('прибавка к сборке, мс: средняя', int(np.mean(dt)), 'макс', int(np.max(dt)))
        used = [r for r in rows if r['used']]; print('использован банк в', len(used), 'из', len(rows)); ok &= len(used) > 0 and not nreq and all(not r['err'] for r in rows) and all(r['clip'] == 0 for r in rows) and max(r['ub_ms'] for r in rows) <= 2000
        ok &= all(r.get('m1_in_scale', True) and r.get('m1_ok_pitch', True) for r in rows); ok &= all(r['tp'] <= -.3 and -12.5 <= r['lufs'] <= -8.5 for r in rows)
        # разнообразие между сидами/подсказками: попарные расстояния лог-спектра и центроида; до/после
        def div(idx):
            D = []; v = [(z[idx], z[idx + 2]) for z in allb]
            for i in range(len(v)):
                for j in range(i + 1, len(v)): D.append(float(np.sqrt(np.mean((v[i][0] - v[j][0]) ** 2))))
            c = [z[idx + 2] for z in allb]; return float(np.mean(D)), float(np.std(np.log2(c)))
        d1, c1 = div(0); d0, c0 = div(1); R['diversity'] = dict(spec_dist_before=d0, spec_dist_after=d1, cen_logstd_before=c0, cen_logstd_after=c1, cen_mean_before=int(np.mean([z[3] for z in allb])), cen_mean_after=int(np.mean([z[2] for z in allb])), cent_std_in_time_before=float(np.mean([z[5] for z in allb])), cent_std_in_time_after=float(np.mean([z[4] for z in allb])))
        mel_ok = [r['name'] for r in rows if r.get('mel_layers')]; R['mel_found'] = f"{len(mel_ok)}/{len(rows)}"; rd = [r['rel_diff_db'] for r in rows]; cr = [r['corr'] for r in rows]
        R['nulltest'] = dict(rel_hp150_median=float(np.median([r['rel_diff_hp150_db'] for r in rows])), corr_hp150_median=float(np.median([r['corr_hp150'] for r in rows])), rel_diff_median=float(np.median(rd)), corr_median=float(np.median(cr)), rel=rd, corr=cr); print('нуль-тест: rel diff медиана', np.median(rd), 'дБ; корреляция медиана', np.median(cr), '| выше 150 Гц: rel', R['nulltest']['rel_hp150_median'], 'corr', R['nulltest']['corr_hp150_median'], '| лупов-мелодий найдено', R['mel_found'], '| центроиды по сидам', [r['cen'] for r in rows], 'без банка', [r['cen_base'] for r in rows])
        print('разнообразие (до → после):', json.dumps(R['diversity']))
    b.close()
json.dump(R, open(f'{OUT}/report.json', 'w'), indent=1, default=str); print('ИТОГ:', 'OK' if ok else 'ЕСТЬ ЗАМЕЧАНИЯ')
shutil.rmtree(OLD, ignore_errors=True); sys.exit(0 if ok else 1)
