#!/usr/bin/env python3
"""Аудит сигнатурных звуков и эмбиент-слоёв (v28) без ушей: NaN, пик, RMS-нормировка, «мяу» (рост центроида пока нота звучит, yowJS как в preset_audit), длительность, крест-фактор.
python3 tools/sig_audit.py [--n 12]"""
import sys, os, json, threading, http.server, functools
from playwright.sync_api import sync_playwright
a = sys.argv[1:]; N = int(a[a.index('--n') + 1]) if '--n' in a else 12
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app')
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a, **k): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=ROOT)); threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f'http://127.0.0.1:{srv.server_port}/index.html'; LIB = f'http://127.0.0.1:{srv.server_port}/lib/'
JS = """async (n) => { await TSL.libInit(); await TSL.smpInit(); const out = {}, mk = (s) => { let a = s >>> 0; return () => { a = (a + 0x6D2B79F5) >>> 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; };
 for (const k of ['pluck', 'zap', 'swell', 'tick', 'breath', 'sub', 'chirp']) { const rows = [];
  for (let i = 0; i < n; i++) { const R = mk(i * 77 + 5), base = 72 + Math.floor(R() * 12), ms = [base, base + [2, 3, 4, 5][Math.floor(R() * 4)], base + [5, 7, 9][Math.floor(R() * 3)]], spb = 240 / (80 + Math.floor(R() * 90));
   const x = TSL.sigRender(k, ms, R, spb), x1 = TSL.sigRender(k, [ms[0]], R, spb);   /* «мяу» мерим по одной ноте (серия нот даёт рост верха на каждой атаке) */ let nan = 0, pk = 0, e = 0, c = 0; for (const ch of x) for (let j = 0; j < ch.length; j++) { const v = ch[j]; if (!isFinite(v)) nan++; else { pk = Math.max(pk, Math.abs(v)); if (Math.abs(v) > 1e-4) { e += v * v; c++; } } }
   let yw = 0; try { yw = TSL.yowJS(x1); } catch (er) { yw = -1; }
   rows.push({ nan, pk, rms: 20 * Math.log10(Math.sqrt(e / Math.max(1, c) / 2) + 1e-9), crest: 20 * Math.log10(pk / (Math.sqrt(e / Math.max(1, c) / 2) + 1e-9)), dur: x[0].length / 44100, yow: yw }); }
  out[k] = rows; } return out; }"""
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox']); ctx = b.new_context(); ctx.add_init_script(f"window.TS_LIB_BASE='{LIB}'"); pg = ctx.new_page(); pg.goto(URL); pg.wait_for_function('!!window.TSL', timeout=60000); r = pg.evaluate(JS, N); b.close()
import statistics as st; bad = 0
print('kind     NaN  peak  rms_dB crest  dur_s  yow(max)  yow>9')
for k, rows in r.items():
    y = [x['yow'] for x in rows]; nb = sum(1 for v in y if v > 9) + sum(1 for x in rows if x['nan'] or x['pk'] > 1.5); bad += nb
    print(f"{k:8s} {sum(x['nan'] for x in rows):3d}  {max(x['pk'] for x in rows):.2f}  {st.mean(x['rms'] for x in rows):6.1f} {st.mean(x['crest'] for x in rows):5.1f}  {st.mean(x['dur'] for x in rows):.2f}   {max(y):6.1f}   {sum(1 for v in y if v > 9)}")
print('FAIL' if bad else 'OK', bad)
