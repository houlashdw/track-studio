#!/usr/bin/env python3
"""Тест пересборки референса (v33): python3 tools/test_recreate.py [OUT] [--ref REF.wav]
 1) без ref побитово = origin/main (хэш PCM, 2 подсказки);  2) analyze на синтетическом референсе (трек движка): bpm, число тактов, тональность;
 3) ref k=1: события = спек (кик/снейр/бас 100 %, bpm точный, секции по тактам, кривая), k=.5 — между, повтор сида детерминирован, чужой ref не ломает;
 4) (если есть --ref) analyze реального референса: диапазоны. Выход: код 0 = всё OK."""
import sys, os, json, threading, http.server, functools, subprocess, shutil, base64, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import recreate as RC
from playwright.sync_api import sync_playwright
HERE = os.path.dirname(os.path.abspath(__file__)); APP = os.path.join(HERE, '..', 'app')
OUT = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith('--') else '/tmp/test_recreate'
REF = sys.argv[sys.argv.index('--ref') + 1] if '--ref' in sys.argv else None
BASE = sys.argv[sys.argv.index('--base') + 1] if '--base' in sys.argv else 'origin/main'   # ревизия «до» (после пуша: --base HEAD~1)
os.makedirs(OUT, exist_ok=True)
fails = []
def check(name, ok, info=''):
    print(('OK   ' if ok else 'FAIL ') + name + ('  ' + str(info) if info != '' else ''), flush=True)
    if not ok: fails.append(name)

def serve(root):
    class Q(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a, **k): pass
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=root)); threading.Thread(target=srv.serve_forever, daemon=True).start(); return srv

HASH = """async([pr,seed,ref])=>{const o={seed,noStore:true};if(ref)o.ref=ref;const r=await TSL.generate(pr,o);let h=2166136261;const L=r.L,R=r.R;for(let i=0;i<L.length;i+=7){h^=Math.round(L[i]*32767)&0xffff;h=Math.imul(h,16777619);h^=Math.round(R[i]*32767)&0xffff;h=Math.imul(h,16777619)}
 return{h:(h>>>0).toString(36),n:L.length,ev:TSL.lastEvents,info:{ref:r.info.ref,bpm:r.info.bpm}}}"""

def run_page(root, jobs):
    srv = serve(root); out = []
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox'])
        ctx = b.new_context(); ctx.add_init_script("window.TS_LIB_BASE='http://127.0.0.1:%d/lib/'" % srv.server_port)
        ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith('http://127.0.0.1') or r.request.url.startswith(('data:', 'blob:')) else r.abort())
        pg = ctx.new_page(); pg.on('pageerror', lambda e: print('PAGE ERROR', str(e)[:200])); pg.goto('http://127.0.0.1:%d/index.html' % srv.server_port); pg.wait_for_function('!!window.TSL', timeout=60000)
        for j in jobs: out.append(pg.evaluate(HASH, j))
        b.close()
    srv.shutdown(); return out

# 1) без ref = origin/main
head = tempfile.mkdtemp(dir='/dev/shm')
try:
    src = subprocess.run(['git', 'show', BASE + ':app/index.html'], capture_output=True, cwd=HERE, text=True).stdout
    open(os.path.join(head, 'index.html'), 'w').write(src)
    for d in os.listdir(APP):
        if d != 'index.html' and not os.path.exists(os.path.join(head, d)): os.symlink(os.path.abspath(os.path.join(APP, d)), os.path.join(head, d))
    jobs = [['trap dark', 5, None], ['lofi piano', 9, None]]
    a = run_page(os.path.abspath(APP), jobs); b = run_page(head, jobs)
    for i, j in enumerate(jobs): check('без ref побитово = origin/main (%s)' % j[0], a[i]['h'] == b[i]['h'] and a[i]['n'] == b[i]['n'], a[i]['h'])
finally:
    shutil.rmtree(head, ignore_errors=True)

# 2) синтетический референс: трек движка 'trap' seed 3 -> analyze
srv0 = None
def engine_wav(pr, seed):
    r = run_page(os.path.abspath(APP), [[pr, seed, None]])[0]; return r
JSW = """async([pr,seed])=>{const r=await TSL.generate(pr,{seed,noStore:true});const b=TSL.wavBlob(r.L,r.R),u=new Uint8Array(await b.arrayBuffer());let s='';for(let i=0;i<u.length;i+=32768)s+=String.fromCharCode.apply(null,u.subarray(i,i+32768));return{b64:btoa(s),root:r.info.root,mode:r.info.mode,bpm:TSL.lastEvents.bpm,secs:TSL.lastEvents.sections.map(x=>[x.name,x.t0,x.t1])}}"""
srv = serve(os.path.abspath(APP))
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox'])
    ctx = b.new_context(); ctx.add_init_script("window.TS_LIB_BASE='http://127.0.0.1:%d/lib/'" % srv.server_port)
    ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith('http://127.0.0.1') or r.request.url.startswith(('data:', 'blob:')) else r.abort())
    pg = ctx.new_page(); pg.goto('http://127.0.0.1:%d/index.html' % srv.server_port); pg.wait_for_function('!!window.TSL', timeout=60000)
    g = pg.evaluate(JSW, ['trap dark 808', 3]); b.close()
srv.shutdown()
sw = os.path.join(OUT, 'syn.wav'); open(sw, 'wb').write(base64.b64decode(g['b64']))
spec = RC.analyze(sw, 40.0, verbose=False); json.dump(spec, open(os.path.join(OUT, 'syn_spec.json'), 'w'))
check('analyze: bpm синтетики (%.2f)' % g['bpm'], abs(spec['bpm'] - g['bpm']) / g['bpm'] < .006, round(spec['bpm'], 2))
check('analyze: структура спека', all(k in spec for k in ('bpm', 'phase', 'nbars', 'key', 'secs', 'loud', 'pat', 'bars', 'bass', 'lead', 'chords', 'motif', 'spectrum')) and len(spec['bars']) == spec['nbars'] and sum(s['bars'] for s in spec['secs']) == spec['nbars'])
check('analyze: тоника в 12 pc, лад из набора', 0 <= spec['key']['root'] < 12 and spec['key']['mode'] in RC.MODES, spec['key']['root'])
check('analyze: бас найден', spec['diag']['bass_cov'] > .4, spec['diag']['bass_cov'])
check('analyze: без аудио в спеке', len(json.dumps(spec)) < 400000, len(json.dumps(spec)))

# 3) ref в движке (спек синтетики и, если есть, реального референса)
specs = [('syn', spec)]
if REF and os.path.exists(REF):
    sp2 = RC.analyze(REF, None, verbose=False, key=(7, 'minor')); specs.append(('ref', sp2))
    check('ref: bpm 98–101, тактов 18–22', 98 <= sp2['bpm'] <= 101 and 18 <= sp2['nbars'] <= 22, (sp2['bpm'], sp2['nbars']))
for nm, sp in specs:
    jobs = [['', 7, dict(sp, k=1.0)], ['', 7, dict(sp, k=1.0)], ['', 8, dict(sp, k=.5)], ['dark', 7, dict(sp, k=.0)]]
    r = run_page(os.path.abspath(APP), jobs); e1 = RC.events_struct(r[0]['ev'], sp['bpm'], sp['nbars']); e5 = RC.events_struct(r[2]['ev'], sp['bpm'], sp['nbars'])
    check('%s: bpm движка = спек (±.01)' % nm, abs(r[0]['ev']['bpm'] - sp['bpm']) < .01, r[0]['ev']['bpm'])
    check('%s: повтор сида/ref детерминирован' % nm, r[0]['h'] == r[1]['h'])
    secs = [round((s['t1'] - s['t0']) / (240 / sp['bpm'])) for s in r[0]['ev']['sections']]
    check('%s: форма по тактам = спек' % nm, secs == [s['bars'] for s in sp['secs']], secs)
    c1 = RC.cmp_struct(sp, e1, sp['nbars'], ''); c5 = RC.cmp_struct(sp, e5, sp['nbars'], ''); c0 = RC.cmp_struct(sp, RC.events_struct(r[3]['ev'], sp['bpm'], sp['nbars']), sp['nbars'], '')
    check('%s: k=1 кик/снейр/бас по событиям ≥ .95' % nm, c1['pat_f1_kick'] >= .95 and c1['pat_f1_snare'] >= .95 and c1['bass_note_recall'] >= .95, (c1['pat_f1_kick'], c1['pat_f1_snare'], c1['bass_note_recall']))
    check('%s: k=1 лид по событиям (recall ≥ .9)' % nm, c1['lead_note_recall'] >= .9, c1['lead_note_recall'])
    check('%s: k=.5 между k=0 и k=1 (кик, бас)' % nm, c0['pat_f1_kick'] - .02 <= c5['pat_f1_kick'] <= c1['pat_f1_kick'] + .001 and c0['bass_note_recall'] - .02 <= c5['bass_note_recall'] <= c1['bass_note_recall'] + .001, (c0['pat_f1_kick'], c5['pat_f1_kick'], c1['pat_f1_kick'], c0['bass_note_recall'], c5['bass_note_recall']))
    check('%s: info.ref есть, took k=1 полный' % nm, r[0]['info']['ref'] and r[0]['info']['ref']['took']['k'] == sp['nbars'])
print('ИТОГ:', 'OK' if not fails else 'FAIL ' + ', '.join(fails)); sys.exit(1 if fails else 0)
