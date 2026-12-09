#!/usr/bin/env python3
"""Аудит басса/808 (v9): события E.bass из compose и аудио-стем 808 (после сайдчейна и искажений) для набора подсказок/сидов.
Запуск: python3 tools/bass_audit.py [--json f] [--quick]   (playwright, numpy, Chrome как в test_local.py)
Метрики: онсетов на такт (хук/куплет/брейк), разных высот на 4 такта, ритмическая энтропия (по 16 шагам), доля глайдов, средняя длина в 1/16,
энергия 30–90 Гц (дБ), присутствие 100–400 Гц относительно 30–90 (дБ), крест-фактор стема, доля тишины внутри секций."""
import sys, os, json, base64, threading, http.server, functools
import numpy as np
from scipy.signal import butter, sosfilt
from playwright.sync_api import sync_playwright
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app')
PR = [('', 11), ('trap', 12), ('heavy 808 trap', 13), ('drill slide 808', 14), ('dark phonk', 15), ('lofi chill', 16), ('jump', 17), ('break', 18), ('rage distort', 19), ('soft piano', 20), ('hyperpop glitch', 21), ('ambient dream', 22)]
if '--quick' in sys.argv: PR = PR[:4]
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a, **k): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=ROOT)); threading.Thread(target=srv.serve_forever, daemon=True).start()
url = f'http://127.0.0.1:{srv.server_port}/index.html'; LIB = f'http://127.0.0.1:{srv.server_port}/lib/'
JS = """async([pr,seed])=>{const r=await TSL.generate(pr,{seed,noStore:true,keepStems:true});const st=TSL.stems,n=Math.floor(st.bs.length/4),d=new Float32Array(n);for(let i=0;i<n;i++)d[i]=(st.bs[4*i]+st.bs[4*i+1]+st.bs[4*i+2]+st.bs[4*i+3])/4;
 const u=new Uint8Array(d.buffer);let s='';for(let i=0;i<u.length;i+=32768)s+=String.fromCharCode.apply(null,u.subarray(i,i+32768));
 return{info:{bpm:r.info.bpm,secs:r.info.secs,pid:r.info.pid,b8:r.info.line.match(/808 (\\w+)/)[1],d:r.info.dist.b808,ms:r.info.ms,sem:r.info.sem||null},bass:TSL.lastBass,b64:btoa(s),sr:st.SR/4}}"""
rows = []
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox'])
    ctx = b.new_context(); ctx.add_init_script(f"window.TS_LIB_BASE='{LIB}'"); pg = ctx.new_page(); pg.goto(url); pg.wait_for_function('!!window.TSL', timeout=20000)
    for pr, sd in PR:
        r = pg.evaluate(JS, [pr, sd]); x = np.frombuffer(base64.b64decode(r['b64']), dtype=np.float32); sr = r['sr']; inf = r['info']; spb = 60 / inf['bpm'] * 4
        ev = r['bass']; row = {'pr': pr or 'free', 'seed': sd, 'b8': inf['b8'], 'pid': inf['pid']}
        def sec_of(t):
            for s in inf['secs']:
                if s['t0'] <= t < s['t1']: return s['name']
        by = {}
        for e in ev: by.setdefault(sec_of(e['t']), []).append(e)
        for nm in ('hook', 'verse', 'break'):
            ss = [s for s in inf['secs'] if s['name'] == nm]; nb = sum(round((s['t1'] - s['t0']) / spb) for s in ss)
            if not nb: continue
            es = by.get(nm, []); row['on_' + nm] = len(es) / nb
        # различные высоты на 4 такта
        bars = {}
        for e in ev: bars.setdefault(int(e['t'] // spb), []).append(e)
        pit = []; 
        for b0 in range(0, int(inf['secs'][-1]['t1'] // spb) - 3, 4):
            ms = {round(e['m']) % 12 + 100 * (round(e['m']) // 12) for k in range(4) for e in bars.get(b0 + k, [])}
            if ms: pit.append(len(ms))
        row['pitch4'] = float(np.mean(pit)) if pit else 0
        steps = np.zeros(16)
        for e in ev: steps[int(round((e['t'] % spb) / (spb / 16))) % 16] += 1
        pr_ = steps / max(1, steps.sum()); row['ent'] = float(-(pr_[pr_ > 0] * np.log2(pr_[pr_ > 0])).sum())
        row['glide'] = float(np.mean([1 if e.get('leg') else 0 for e in ev])) if ev else 0
        row['len16'] = float(np.mean([e['d'] / (spb / 16) for e in ev])) if ev else 0
        n = 1 << int(np.ceil(np.log2(len(x)))); S_ = np.abs(np.fft.rfft(x, n)) ** 2; f = np.fft.rfftfreq(n, 1 / sr)
        e1 = S_[(f >= 30) & (f < 90)].sum() + 1e-18; e2 = S_[(f >= 100) & (f < 400)].sum() + 1e-18
        row['sub_db'] = float(10 * np.log10(e1 / len(x))); row['harm_db'] = float(10 * np.log10(e2 / e1)); row['crest'] = float(20 * np.log10(np.abs(x).max() / (np.sqrt((x ** 2).mean()) + 1e-12)))
        hs = [s for s in inf['secs'] if s['name'] == 'hook']
        if hs:
            h = x[int(hs[0]['t0'] * sr):int(hs[0]['t1'] * sr)]; w = int(sr * .05); fr = np.array([np.sqrt((h[i:i + w] ** 2).mean()) for i in range(0, len(h) - w, w)]); row['gap_hook'] = float((fr < fr.max() * .03).mean())
        # v9.1: дыры — самый длинный участок (в тактах) и доля кадров 50 мс ниже -25 дБ от хука; полный стем и полоса 30-100 Гц; стоп перед хуком (последние 4 шага такта) не считается
        w50 = int(sr * .05)
        for tag, sig in (('', x), ('S', sosfilt(butter(4, [30, 100], 'bp', fs=sr, output='sos'), x))):
            fr = np.array([np.sqrt((sig[i:i + w50] ** 2).mean()) for i in range(0, len(sig) - w50, w50)]); ref = max([np.sqrt((fr[int(h['t0'] / .05):int(h['t1'] / .05)] ** 2).mean()) for h in hs] or [fr.max()]) + 1e-12
            low = 20 * np.log10(fr / ref + 1e-12) < -25
            for k, s_ in enumerate(inf['secs']):
                if s_['name'] not in ('hook', 'verse', 'break'): continue
                nxh = k + 1 < len(inf['secs']) and inf['secs'][k + 1]['name'] == 'hook'
                a0, a1 = int(s_['t0'] / .05), int(s_['t1'] / .05) - (int(spb * .25 / .05) if nxh else 0); seg = low[a0:a1]; run = mx = 0
                for q in seg: run = run + 1 if q else 0; mx = max(mx, run)
                key = 'hole' + tag + '_' + s_['name']; row[key] = max(row.get(key, 0), mx * .05 / spb)
                key = 'sil' + tag + '_' + s_['name']; row.setdefault(key + '_n', []).append(float(seg.mean()) if len(seg) else 0); row[key] = float(np.mean(row[key + '_n']))
        row['dist'] = (inf['d'] or ['-'])[0]; row['ms'] = inf['ms'] / 1000; rows.append(row)
        print(f"{row['pr'][:16]:16s} {row['b8']:6s} d={row['dist']:5s} on h/v/b {row.get('on_hook',0):4.1f}/{row.get('on_verse',0):4.1f}/{row.get('on_break',0):4.1f}  pitch4 {row['pitch4']:.1f}  ent {row['ent']:.2f}  gl {row['glide']:.2f}  len {row['len16']:.1f}  sub {row['sub_db']:.1f}  harm {row['harm_db']:.1f}  crest {row['crest']:.1f}  gap {row.get('gap_hook',0):.2f} | hole(bars) h/v/b {row.get('hole_hook',0):.2f}/{row.get('hole_verse',0):.2f}/{row.get('hole_break',0):.2f} sub {row.get('holeS_hook',0):.2f}/{row.get('holeS_verse',0):.2f}/{row.get('holeS_break',0):.2f} sil% h/v/b {100*row.get('sil_hook',0):.0f}/{100*row.get('sil_verse',0):.0f}/{100*row.get('sil_break',0):.0f}", flush=True)
    b.close()
keys = ['on_hook', 'on_verse', 'on_break', 'pitch4', 'ent', 'glide', 'len16', 'sub_db', 'harm_db', 'crest', 'gap_hook', 'hole_hook', 'hole_verse', 'hole_break', 'holeS_hook', 'holeS_verse', 'holeS_break', 'sil_hook', 'sil_verse', 'sil_break', 'silS_hook', 'silS_verse', 'silS_break']
print('MEAN', {k: round(float(np.mean([r.get(k, 0) for r in rows])), 2) for k in keys})
if '--json' in sys.argv: json.dump(rows, open(sys.argv[sys.argv.index('--json') + 1], 'w'), ensure_ascii=False, indent=1)
