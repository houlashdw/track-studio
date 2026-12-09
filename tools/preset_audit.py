#!/usr/bin/env python3
"""Аудит пресетов локального движка без прослушивания: рендерит ноты каждого пресета в headless Chrome (настоящий app/index.html) и считает
прокси-метрики: спектр (центроид, спад 99,9 %, число гармоник), огибающую (атака, спад −20 дБ, длина, хвост), стерео (корреляция, ширина M/S),
крест-фактор, слои и FX-цепочку. «Заглушка»-тембры (тонкие, короткие, узкие, один осциллятор, сухие) помечаются FAIL.
Запуск: python3 tools/preset_audit.py [--json out.json] [--all] [--calib] [--mutants N [--only-mut]] [--ik]   (--all — и скрытые, --calib — подсказка по уровням lv, --mutants — ещё N мутантов mutatePreset с отчётом по семействам и разнообразию)"""
import sys, os, json, base64, threading, http.server, functools
import numpy as np
from playwright.sync_api import sync_playwright
ROOT = os.environ.get('AUDIT_ROOT') or os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'); SR = 44100
args = sys.argv[1:]; NMUT = int(args[args.index('--mutants') + 1]) if '--mutants' in args else 0; NGEN = int(args[args.index('--gen') + 1]) if '--gen' in args else 0; ONLYGEN = '--only-gen' in args; IK = '--ik' in args; ONLYMUT = '--only-mut' in args; OUTJ = args[args.index('--json') + 1] if '--json' in args else None; ALL = '--all' in args; CAL = '--calib' in args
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
    # v8: «мяуканье» (yow) — скорость движения центроида/форманты внутри ноты; «игрушка» (plink/pulse) — мало парциалов + быстрый спад / квадрат
    def band_c(fr_, lo, hi):
        sel = (fr_ >= lo) & (fr_ <= hi); return lambda S_: float((S_[sel] * fr_[sel]).sum() / (S_[sel].sum() + 1e-12))
    hop = int(.01 * SR); i1 = ip + int(.04 * SR); i2 = min(len(m) - 2048, (act[-1] if len(act) else len(m)) - 1); trc = []; trf = []
    if i2 - i1 > 5 * hop:
        fr2 = np.fft.rfftfreq(2048, 1 / SR); cf = band_c(fr2, 200, 5000); cff = band_c(fr2, 400, 3500); win = np.hanning(2048)
        for i in range(i1, i2, hop):
            seg = m[i:i + 2048]
            if np.sqrt((seg ** 2).mean()) < np.sqrt((m[ip:ip + 2048] ** 2).mean()) * 10 ** (-12 / 20): continue   # только пока нота ещё держится (−12 дБ от пика): затухание плака — не «мяу»
            S2 = np.abs(np.fft.rfft(seg * win)); trc.append(np.log2(cf(S2) + 1)); trf.append(np.log2(cff(S2) + 1))
    def slope(t):   # «мяу» = центроид РАСТЁТ быстро (вау-свип, глайд, формантный «йоу»); естественное затухание плака (центроид падает) — не мяу
        t = np.array(t)
        if len(t) < 9: return 0.0, 0.0
        t = np.convolve(t, np.ones(3) / 3, 'valid'); best = 0.0
        for k in range(6, min(13, len(t))):
            d = (t[k:] - t[:-k]); mx = float(d.max())
            if mx >= .2: best = max(best, mx / (k * .01))
        return best, float(t.max() - t.min())
    yow, span = slope(trc); yowf, _ = slope(trf)
    w0 = m[i0:i0 + 6615] * np.hanning(min(6615, len(m[i0:i0 + 6615]))); S3 = np.abs(np.fft.rfft(np.pad(w0, (0, 8192 - len(w0))), 8192)) ** 2; fr3 = np.fft.rfftfreq(8192, 1 / SR); sel3 = (fr3 > 100) & (fr3 < 12000); P3 = S3[sel3]
    pks3 = sorted([P3[i] for i in range(1, len(P3) - 1) if P3[i] > P3[i - 1] and P3[i] >= P3[i + 1]], reverse=True); top3 = float(sum(pks3[:3]) / (P3.sum() + 1e-12)) if pks3 else 0
    amp = lambda k: float(np.sqrt(S3[(fr3 > f0 * k * .97) & (fr3 < f0 * k * 1.03)].max() if ((fr3 > f0 * k * .97) & (fr3 < f0 * k * 1.03)).any() else 0))
    odd = np.mean([amp(k) for k in (3, 5, 7)]); even = np.mean([amp(k) for k in (2, 4, 6)]); oe = float(odd / (even + 1e-9)) if f0 * 7 < 11000 else 1.0
    fin = bool(np.isfinite(l).all() and np.isfinite(r).all() and np.abs(m).max() < 6)
    return dict(yow=yow, yowf=yowf, span=span, top3=top3, oe=min(oe, 99.0), fin=fin, len=ln, att=att, dec=dec20, tail=max(0, ln - d), cen=cen, roll=roll, harm=hc, crest=crest, corr=corr, wid=wid, rms=20 * np.log10(r1), pk=20 * np.log10(np.abs(m).max() + 1e-9))
YT = float(os.environ.get('YOW_T', 5.0)); TOP3 = float(os.environ.get('TOP3_T', .55))
def grade(role, row, ds):
    f = []; r = role[0] if row.get('main') is None else row['main']
    if row.get('fin', 1) < 1: f.append('NaN/взрыв')
    if r == 'T':
        if row['corr'] > .995: f.append('узкий (корр. %.3f)' % row['corr'])
        if row['len'] < .15: f.append('блип')
        return f
    if ds['layers'] < 2: f.append('1 осциллятор/слой')
    if max(row.get('yow', 0), row.get('yowf', 0)) > YT: f.append('мяу (yow %.1f окт/с)' % max(row['yow'], row['yowf']))
    if r in 'LCAS' and row.get('top3', 0) > TOP3 and row['dec'] < .7: f.append('плинк (топ-3 парциала %.2f, спад %.2fс)' % (row['top3'], row['dec']))
    if r in 'LCAS' and row.get('oe', 1) > 8 and row['len'] < .45: f.append('пульс-блип (нечёт/чёт %.0f)' % row['oe'])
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
        lst = pg.evaluate('([n,g,k])=>TSL.auditSetup(n,g,k)', [NMUT, NGEN, IK]); res = []
        for it in lst:
            if IK and not it['name'].startswith('ik_'): continue
            if not ALL and not it['pick']: continue
            if ONLYMUT and not it.get('mut'): continue
            if ONLYGEN and not it.get('gen'): continue
            roles = it['role']; main = roles[0]; rows = []; ds = pg.evaluate('n=>TSL.auditDescribe(n)', it['name'])
            for m in NOTES[main]:
                o = pg.evaluate('([n,m,d])=>TSL.auditRender(n,m,d,.8)', [it['name'], m, DUR[main]]); l = dec(o['l'], o['n']); r = dec(o['r'], o['n']); f0 = 440 * 2 ** ((m - 69) / 12)
                rows.append(analyse(l, r, f0, DUR[main]))
            row = {k: float(np.mean([x[k] for x in rows])) for k in rows[0]}; row['main'] = main; fl = grade(roles, row, ds)
            res.append(dict(gen=bool(it.get('gen')), name=it['name'], role=roles, tag=it['tag'], eng=it['eng'], pick=it['pick'], mut=bool(it.get('mut')), base=it.get('base'), p=it.get('p'), layers=ds['layers'], fx=ds['fx'], m=row, fail=fl))
        b.close()
    return res
def pvec(p):   # нормированный вектор параметров стек-пресета (для расстояния между вариантами)
    fx = p.get('fx', {}); L = p['L']; v = []; g = lambda k, i, d, sc: (fx[k][i] / sc if fx.get(k) and len(fx[k]) > i else d)
    v += [fx.get('hp', 0) / 300, fx.get('sat', 0) / 4.8, g('lp', 0, 0, 6500), g('lp', 1, 0, 1.4), g('lp', 2, 0, .5), g('lp', 3, 0, 1.6), fx.get('tilt', 0) / 4, g('ens', 0, 0, 1.5), g('ens', 1, 0, 12), g('ens', 2, 0, .5), g('amb', 0, 0, .5), g('amb', 1, 0, 1.6), g('trem', 1, 0, .22), fx.get('atk', 0) / 25, fx.get('rel', 0)]
    d = fx.get('dist'); v += [(1.0 if d and d[0] == t else 0) * (d[1] if d else 0) for t in ['soft', 'hard', 'tube', 'fold', 'crush', 'tape', 'ring', 'mbh', 'mbl']]
    v += [1.0 if fx.get(k) else 0 for k in ['flg', 'phs', 'apan', 'fmt']] + [len(L) / 5, float(np.mean([l['g'] for l in L])), float(np.mean([abs(l.get('dc', 0)) for l in L])) / 14, float(np.mean([abs(l.get('pan', 0)) for l in L])), sum(1 for l in L if l.get('oc')) / 3]
    return np.array(v, dtype=float)
def mut_report(res):
    mu = [x for x in res if x.get('mut')]; base = {x['name']: x for x in res if not x.get('mut')}; ok = [x for x in mu if not x['fail']]
    print(f"\n=== МУТАНТЫ: {len(mu)}, проходят аудит {len(ok)} ({100 * len(ok) / max(1, len(mu)):.0f}%), FAIL {len(mu) - len(ok)} ===")
    from collections import Counter
    c = Counter(r.split(' (')[0] for x in mu for r in x['fail']); print('причины FAIL:', dict(c))
    fam = {}
    for x in mu: fam.setdefault(x['base'], []).append(x)
    bad = []; dsts = []; cs = []; dbase = []; cbase = []
    for b, L in sorted(fam.items()):
        nf = sum(1 for x in L if x['fail']); rate = nf / len(L)
        if rate >= .5: bad.append((b, nf, len(L)))
        V = [pvec(x['p']) for x in L if x.get('p')]
        if len(V) > 1: dsts += [float(np.linalg.norm(V[i] - V[j])) for i in range(len(V)) for j in range(i + 1, len(V))]
        cl = [np.log2(x['m']['cen']) for x in L]; cs.append(float(np.std(cl))) if len(cl) > 1 else None
        if b in base and base[b].get('p'): bv = pvec(base[b]['p']); dbase += [float(np.linalg.norm(pvec(x['p']) - bv)) for x in L if x.get('p')]; cbase += [abs(np.log2(x['m']['cen']) - np.log2(base[b]['m']['cen'])) for x in L]
    print(f"разнообразие: расстояние параметров между мутантами одного семейства {np.mean(dsts):.2f} (между мутантом и базой {np.mean(dbase):.2f}); разброс центроида внутри семейства σ {np.mean(cs):.2f} окт, отклонение центроида от базы {np.mean(cbase):.2f} окт; всего семейств {len(fam)}, плохих (≥50% FAIL): {bad}")
    ty = Counter((x['p']['fx'].get('dist') or ['нет'])[0] for x in mu if x.get('p')); print('типы искажений у мутантов:', dict(ty), '| с flanger/phaser/autopan/formant:', {k: sum(1 for x in mu if x['p']['fx'].get(k)) for k in ['flg', 'phs', 'apan', 'fmt']})
    if OUTJ: json.dump({'bad': bad}, open(OUTJ + '.fam.json', 'w'))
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
    if any(x.get('mut') for x in res): mut_report(res)
if '--regrade' in args:
    res = json.load(open(args[args.index('--regrade') + 1]))
    for x in res: x['fail'] = grade(x['role'], x['m'], {'layers': x['layers'], 'nfx': len(x['fx'])})
else: res = measure()
show(res)
