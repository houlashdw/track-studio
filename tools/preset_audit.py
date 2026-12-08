#!/usr/bin/env python3
"""Аудит пресетов локального движка без прослушивания: рендерит ноты каждого пресета в headless Chrome (настоящий app/index.html) и считает
прокси-метрики: спектр (центроид, спад 99,9 %, число гармоник), огибающую (атака, спад −20 дБ, длина, хвост), стерео (корреляция, ширина M/S),
крест-фактор, слои и FX-цепочку. «Заглушка»-тембры (тонкие, короткие, узкие, один осциллятор, сухие) помечаются FAIL.
Запуск: python3 tools/preset_audit.py [--json out.json] [--all] [--calib]   (--all — и скрытые, --calib — подсказка по уровням lv)"""
import sys, os, json, base64, threading, http.server, functools
import numpy as np
from playwright.sync_api import sync_playwright
ROOT = os.environ.get('AUDIT_ROOT') or os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'); SR = 44100
args = sys.argv[1:]; OUTJ = args[args.index('--json') + 1] if '--json' in args else None; ALL = '--all' in args; CAL = '--calib' in args
NOTES = {'L': [60, 67, 74], 'C': [67, 74, 81], 'A': [67, 72, 79], 'P': [48, 55, 60], 'B': [34, 41, 46], 'S': [60, 67, 72], 'T': [60]}; DUR = {'L': .4, 'C': .3, 'A': .14, 'P': 2.0, 'B': .6, 'S': .25, 'T': 1.5}
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a, **k): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=ROOT)); threading.Thread(target=srv.serve_forever, daemon=True).start()
url = f'http://127.0.0.1:{srv.server_port}/index.html'; LIB = f'http://127.0.0.1:{srv.server_port}/lib/'
def dec(b, n): return np.frombuffer(base64.b64decode(b), dtype=np.float32)[:n].astype(np.float64)
def analyse(l, r, f0, d):
    m = (l + r) / 2; s = (l - r) / 2; a = np.abs(m); h = int(.005 * SR); env = np.sqrt(np.convolve(m * m, np.ones(h) / h, 'same') + 1e-14)
    pk = env.max(); ip = int(env.argmax()); db = 20 * np.log10(env / pk + 1e-9); act = np.where(db > -40)[0]; ln = (act[-1] - act[0]) / SR if len(act) else 0
    i90 = int(np.argmax(env >= .9 * pk)); att = i90 / SR; dd = np.where(db[ip:] < -20)[0]; dec20 = (dd[0] if len(dd) else len(db) - ip) / SR
    i0 = max(0, i90); w = m[i0:i0 + 16384]; w = np.pad(w, (0, max(0, 16384 - len(w)))) * np.hanning(16384); S = np.abs(np.fft.rfft(w)); fr = np.fft.rfftfreq(16384, 1 / SR)
    cen = float((S * fr).sum() / (S.sum() + 1e-12)); cs = np.cumsum(S ** 2); roll = float(fr[np.searchsorted(cs, .999 * cs[-1])]); Sd = 20 * np.log10(S / (S.max() + 1e-12) + 1e-9)
    pk_i = [i for i in range(2, len(S) - 2) if S[i] > S[i - 1] and S[i] >= S[i + 1] and Sd[i] > -38 and 60 < fr[i] < 14000]; hc = 0; last = -1e9
    for i in pk_i:
        if fr[i] - last > max(30, f0 * .6): hc += 1; last = fr[i]
    act_s = m[act[0]:act[-1] + 1] if len(act) else m; rms = np.sqrt((act_s ** 2).mean() + 1e-14); crest = 20 * np.log10(np.abs(m).max() / rms)
    corr = float(np.corrcoef(l, r)[0, 1]) if l.std() > 1e-9 and r.std() > 1e-9 else 1.0; wid = 10 * np.log10(((s ** 2).sum() + 1e-14) / ((m ** 2).sum() + 1e-14))
    r1 = np.sqrt((m[max(0, ip - int(.25 * SR)):ip + int(.25 * SR)] ** 2).mean() + 1e-14)
    return dict(len=ln, att=att, dec=dec20, tail=max(0, ln - d), cen=cen, roll=roll, harm=hc, crest=crest, corr=corr, wid=wid, rms=20 * np.log10(r1), pk=20 * np.log10(np.abs(m).max() + 1e-9))
def grade(role, row, ds):
    f = []; r = role[0] if row.get('main') is None else row['main']
    if r == 'T':
        if row['corr'] > .995: f.append('узкий (корр. %.3f)' % row['corr'])
        if row['len'] < .15: f.append('блип')
        return f
    if ds['layers'] < 2: f.append('1 осциллятор/слой')
    if ds['nfx'] < 3: f.append('сухой')
    mh = {'A': 6, 'B': 4}.get(r, 8); 
    if row['harm'] < mh: f.append('тонкий (гарм. %d)' % row['harm'])
    if row['roll'] < {'A': 3500, 'B': 550, 'P': 1500, 'S': 3000}.get(r, 3500): f.append('мало верха (спад %d Гц)' % row['roll'])
    if row['len'] < {'A': .14, 'B': .3, 'S': .2}.get(r, .4): f.append('короткий блип (%.2f с)' % row['len'])
    if row['corr'] > {'A': .985, 'B': 1.01}.get(r, .975): f.append('узкий (корр. %.3f)' % row['corr'])
    return f
def measure():
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox']); ctx = b.new_context(); ctx.add_init_script(f"window.TS_LIB_BASE='{LIB}'"); pg = ctx.new_page(); pg.on('pageerror', lambda e: print('PAGE ERROR', str(e)[:200])); pg.goto(url); pg.wait_for_function('window.TSL', timeout=20000)
        lst = pg.evaluate('()=>TSL.auditSetup()'); res = []
        for it in lst:
            if not ALL and not it['pick']: continue
            roles = it['role']; main = roles[0]; rows = []; ds = pg.evaluate('n=>TSL.auditDescribe(n)', it['name'])
            for m in NOTES[main]:
                o = pg.evaluate('([n,m,d])=>TSL.auditRender(n,m,d,.8)', [it['name'], m, DUR[main]]); l = dec(o['l'], o['n']); r = dec(o['r'], o['n']); f0 = 440 * 2 ** ((m - 69) / 12)
                rows.append(analyse(l, r, f0, DUR[main]))
            row = {k: float(np.mean([x[k] for x in rows])) for k in rows[0]}; row['main'] = main; fl = grade(roles, row, ds)
            res.append(dict(name=it['name'], role=roles, tag=it['tag'], eng=it['eng'], pick=it['pick'], layers=ds['layers'], fx=ds['fx'], m=row, fail=fl))
        b.close()
    return res
def show(res):
    print(f"{'пресет':16s} {'роль':4s} {'движ':5s} {'сл':>2s} {'fx':>2s} {'гарм':>4s} {'центр':>6s} {'спад999':>6s} {'атак':>5s} {'-20дБ':>5s} {'длина':>5s} {'корр':>5s} {'M/S дБ':>6s} {'крест':>5s} {'RMS':>5s}  итог")
    for x in res:
        m = x['m']; print(f"{x['name']:16s} {x['role']:4s} {x['eng']:5s} {x['layers']:2d} {len(x['fx']):2d} {m['harm']:4.0f} {m['cen']:6.0f} {m['roll']:6.0f} {m['att']:5.3f} {m['dec']:5.2f} {m['len']:5.2f} {m['corr']:5.2f} {m['wid']:6.1f} {m['crest']:5.1f} {m['rms']:5.1f}  " + ('FAIL: ' + '; '.join(x['fail']) if x['fail'] else 'ok'))
    nf = sum(1 for x in res if x['fail']); print(f'\nвсего {len(res)}, FAIL {nf}, ok {len(res) - nf}; среднее: гарм. {np.mean([x["m"]["harm"] for x in res]):.1f}, спад999 {np.mean([x["m"]["roll"] for x in res]):.0f} Гц, корр. {np.mean([x["m"]["corr"] for x in res]):.3f}, слоёв {np.mean([x["layers"] for x in res]):.1f}, fx {np.mean([len(x["fx"]) for x in res]):.1f}')
    if CAL:
        tg = {'L': -22, 'C': -24, 'A': -26, 'P': -27, 'B': -27, 'S': -24}; print('\nкалибровка lv (множитель к текущему lv до цели RMS):')
        for x in res:
            if x['role'][0] in tg: print(f"  '{x['name']}': {10 ** ((tg[x['role'][0]] - x['m']['rms']) / 20):.2f},")
    if OUTJ: json.dump(res, open(OUTJ, 'w'), ensure_ascii=False, indent=1)
if '--regrade' in args:
    res = json.load(open(args[args.index('--regrade') + 1]))
    for x in res: x['fail'] = grade(x['role'], x['m'], {'layers': x['layers'], 'nfx': len(x['fx'])})
else: res = measure()
show(res)
