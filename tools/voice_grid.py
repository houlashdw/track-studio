#!/usr/bin/env python3
"""Сетка попадания в бит: карта слотов бита (реальные времена, свинг/триоль, веса) + раскладка слогов голоса динамическим программированием.
Голос не хранится и не печатается; на выходе только времена/доли.
  slot_map(ev, bpm, t0, t1)          -> карта слотов (времена с микросдвигами, веса, «дыры», сетка 16/12, свинг)
  vowel_onsets(x, sr)                -> слоги: метка начала гласной (макс. скорости роста сонорной полосы в озвонч. участке), пик, ударность
  plan(...)                          -> DP: ударные слоги на кик/снейр, фразы на такт, паузы в дырах, растяжка <=15 % слово / <=10 % фраза / <=2 подряд
  render(...)                        -> rubberband R2 --timemap (без --fine), closed-loop по остаточной ошибке рендера
  measure(...)                       -> НЕЗАВИСИМАЯ проверка по готовому аудио (другой детектор + собственный отбор ударных)
CLI: python3 tools/voice_grid.py --beat DIR --vox FILE --out DIR [--t0 S --t1 S]   (DIR = как пишет local_beat.py)"""
import os, sys, json, subprocess, argparse
import numpy as np, soundfile as sf, librosa
from scipy.signal import butter, sosfilt, find_peaks
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'server', 'daw'))
SR = 44100; DSR = 16000; HOP = 80; SWLO, SWHI = .4, .8; RUNMAX = 2; WLIM = .15; PLIM = .10; RRANGE = (.80, 1.30)   # детектор: 16 кГц, шаг 5 мс


# ---------------- карта слотов ----------------
def slot_map(ev, bpm, t0=0., t1=None):
    """ev: kick/snare/hat/perc/b808/lead = [[t, ...]]. Слоты 1/16 (или 1/12 при триольном/свинговом ритме хэтов), время слота = реальное событие
    (кик/снейр приоритетны) либо номинал + медианный микросдвиг класса слота (свинг/humanize бита). -> dict"""
    bar = 240. / bpm; beat = bar / 4; t1 = t1 if t1 is not None else max([e[0] for k in ('kick', 'snare', 'lead') for e in ev.get(k, [])] + [bar]) + bar
    on = np.array(sorted([e[0] for k in ('hat', 'perc', 'lead', 'kick', 'snare', 'arp') for e in ev.get(k, []) if k in ev and t0 - .05 <= e[0] <= t1]))
    ph = (on / beat) % 1.
    f16 = float(np.mean((np.abs(ph - .25) < .07) | (np.abs(ph - .75) < .07))); f8 = float(np.mean(np.abs(ph - .5) < .07))
    f3 = float(np.mean((np.abs(ph - 1 / 3) < .06) | (np.abs(ph - 2 / 3) < .06))); f0 = float(np.mean((ph < .06) | (ph > .94)))
    trip = bool(f3 > .16 and f3 > f16 * 1.1); N = 12 if trip else 16; step = bar / N; per = N // 4
    n = int(np.ceil((t1 - t0) / step)) + N
    # микросдвиг по классам слота внутри доли (свинг/humanize): медиана (t - номинал)/step по событиям у слота
    off = {c: [] for c in range(per)}
    for k in ('hat', 'perc', 'lead', 'kick', 'snare'):
        for e in ev.get(k, []):
            t = e[0]
            if not (t0 <= t <= t1): continue
            q = int(round((t - t0) / step)); d = (t - t0 - q * step) / step
            if abs(d) < .45: off[q % per].append(d)
    cls = {c: (float(np.clip(np.median(v), -.3, .3)) if len(v) >= 8 else 0.) for c, v in off.items()}
    nom = t0 + np.arange(n) * step + np.array([cls[q % per] for q in range(n)]) * step
    W = np.zeros(n); T = nom.copy(); kind = np.zeros(n, int); real = np.zeros(n, bool)
    def put(k, w, code):
        for e in ev.get(k, []):
            t = e[0]; v = float(e[1]) if k in ('kick', 'snare', 'hat', 'perc') else float(e[3]) if len(e) > 3 else .6
            if not (t0 - .02 <= t <= t1): continue
            q = int(round((t - t0) / step))
            if q < 0 or q >= n or abs(t - nom[q]) > .45 * step: continue
            ww = w * (1. if v >= .35 else .35)   # ghost
            if ww > W[q]: W[q] = ww; T[q] = t; kind[q] = code; real[q] = True
            elif ww == W[q] and code == kind[q] and v > 0: pass
    put('hat', .45, 5); put('lead', .9, 4); put('b808', 1.4, 3); put('perc', 1.2, 6); put('kick', 3.0, 1); put('snare', 3.2, 2)
    s = np.arange(n); metric = np.where(s % N == 0, 1.2, np.where(s % per == 0, .7, np.where(s % (per // 2 or 1) == 0, .35, .12)))
    W = W + metric * .25
    # дыры: окно ±полдоли без кика/снейра/808/лида/перкуссии -> пауза голоса «в пустоту бита»
    act = np.zeros(n);
    for q in np.where((kind == 1) | (kind == 2) | (kind == 3) | (kind == 4) | (kind == 6))[0]: act[q] = 1
    h = int(round(per / 2)); hole = np.array([act[max(0, i - h):i + h + 1].sum() == 0 for i in range(n)])
    return dict(T=T, W=W, kind=kind, hole=hole, N=N, step=step, bar=bar, t0=t0, trip=trip, swing=cls, f16=round(f16, 2), f3=round(f3, 2), f8=round(f8, 2),
                hits=np.array(sorted(T[(kind == 1) | (kind == 2)])), flow=flow_of(ev, bpm, trip, cls))


def flow_of(ev, bpm, trip, cls):
    """поток по профилю бита: triplet / drill (3-3-2: кики на 0,3,6/8 шагах) / lazy (большой свинг) / stopstart (редкий кик) / straight"""
    if trip: return 'triplet'
    bar = 240. / bpm; st = bar / 16; ks = np.array([int(round((e[0] % bar) / st)) % 16 for e in ev.get('kick', []) if e[1] > .3])
    if len(ks) > 8:
        c = np.bincount(ks, minlength=16) / len(ks)
        if c[3] + c[6] + c[10] + c[11] > .3 and c[3] > .12: return 'drill'
        if c[0] + c[8] > .8: return 'stopstart'
    if max(abs(v) for v in cls.values()) > .12: return 'lazy'
    return 'straight'


# ---------------- слоги голоса ----------------
def _sm(x, k): return np.convolve(x, np.hanning(k) / np.hanning(k).sum(), 'same') if k > 1 else x


def _track(x, sr=SR, pyin=True):
    x = np.asarray(x, np.float32); x = librosa.resample(x, orig_sr=sr, target_sr=DSR) if sr != DSR else x
    band = sosfilt(butter(3, [250, 3000], 'bandpass', fs=DSR, output='sos'), x)
    e = np.convolve(band ** 2, np.ones(320) / 320, 'same')[::HOP]; env = 10 * np.log10(e + 1e-10)
    if pyin:
        f0, vf, vp = librosa.pyin(x, fmin=70, fmax=600, sr=DSR, frame_length=640, hop_length=HOP, fill_na=0.); m = min(len(vf), len(env)); vo = np.zeros(len(env), bool); vo[:m] = vf[:m]
        vo = np.convolve(vo.astype(float), np.ones(5) / 5, 'same') > .4
    else: vo = np.ones(len(env), bool)
    return env, vo


def local_landmarks(y, expected, win=.07, sr=SR):
    """метка в окне ±win от ожидаемого времени (макс. рост сонорной полосы в озвончённых кадрах, без требования пика): устойчивее свободного детектора -> для closed-loop"""
    env, vo = _track(y, sr); ef = _sm(env, 3); d = np.gradient(ef); fr = HOP / DSR; out = []
    for t in expected:
        a = max(0, int((t - win) / fr)); b = min(len(d), int((t + win) / fr) + 1); seg = np.arange(a, b)
        ok = vo[seg] & (ef[seg] > ef.max() - 45)
        out.append(float(seg[int(np.argmax(np.where(ok, d[seg], -1e9)))] * fr) if ok.any() and d[seg][ok].max() > .25 else np.nan)
    return np.array(out)


def vowel_onsets(x, sr=SR, pyin=True):
    """-> [{t, p, e, prom, dur, score}] время метки (максимум скорости роста сонорной полосы 250–3000 Гц в озвончённом участке перед пиком), пик, конец, ударность"""
    env, vo = _track(x, sr)
    es = _sm(env, 9); ef = _sm(env, 3); mx = es.max(); fr = HOP / DSR
    pk, pr = find_peaks(es, prominence=3., distance=18, height=mx - 40); out = []
    for n, p in enumerate(pk):
        if vo[max(0, p - 3):p + 4].mean() < .5: continue
        lo = pk[n - 1] if n else 0; v = lo + int(np.argmin(es[lo:p + 1])) if p > lo else lo; a = max(p - 28, v, 0)
        seg = np.arange(a, p + 1); d = np.gradient(ef)[seg]; ok = vo[seg] & (ef[seg] >= es[p] - 25)
        if not ok.any(): continue
        d = np.where(ok, d, -1e9); i = int(seg[int(np.argmax(d))])
        z = p
        while z + 1 < len(es) and es[z + 1] > es[p] - 8 and z - p < 60: z += 1
        out.append(dict(t=float(i * fr), p=float(p * fr), e=float(z * fr), prom=float(pr['prominences'][n]), dur=float((z - i) * fr), db=float(es[p])))
    if out:
        pm = np.percentile([o['db'] for o in out], 90)
        for o in out: o['score'] = o['prom'] + .03 * o['dur'] * 1000 + .5 * (o['db'] - pm)
    return out


def find_nuc_alt(x, sr=SR):
    """второй (независимый от плана) детектор: rapfit.find_nuclei, начало гласной v (−6 дБ до пика полосы), ударность по prominence"""
    import rapfit as R
    x = np.asarray(x, np.float32); x = librosa.resample(x, orig_sr=sr, target_sr=22050) if sr != 22050 else x; N, _ = R.find_nuclei(x / (np.abs(x).max() + 1e-9) * .9, 22050, 40)
    return [dict(t=q['v'], p=q['p'], prom=q['prom'], score=q['prom']) for q in N]


def stress_of(nuc, pct=70.):
    sc = np.array([n['score'] for n in nuc]); return sc >= np.percentile(sc, pct)


# ---------------- DP-раскладка ----------------
def dense(G):
    """кандидаты: каждый слот и точки ±1/3 шага (внеслотовые — со штрафом; на них нет ударных слогов)"""
    if 'D' in G: return G['D']
    T, step = G['T'], G['step']; ds = (0., -1 / 3, 1 / 3); Td = np.concatenate([T + d * step for d in ds]); si = np.tile(np.arange(len(T)), 3); off = np.repeat(np.array([0, 1, 1]), len(T))
    o = np.argsort(Td, kind='stable'); G['D'] = dict(T=Td[o], si=si[o], off=off[o].astype(bool)); return G['D']


def dp(tv, stress, brk, G, t_first, r, L=None, lam=40., Wn=.80, bars=True):
    """tv — метки слогов в источнике (с), r — глобальный коэффициент длительности, выход o_i. Состояние = (кандидат, число подряд растянутых <=2).
    Ударные — только на кик/снейр (мягко: промах дорого, но допустим), остальные — на слоты (или рядом, штраф)"""
    L = WLIM if L is None else L; RM = RUNMAX; D = dense(G); T, si, offc = D['T'], D['si'], D['off']; Wt, N = G['W'], G['N']; n = len(tv); lm = (tv - tv[0]) * r; cand = []; Cn = []
    hit = np.isin(G['kind'], (1, 2))
    for i in range(n):
        nom = t_first + lm[i]; c = np.where(np.abs(T - nom) <= Wn)[0]
        if len(c) == 0: c = np.array([int(np.abs(T - nom).argmin())])
        w = Wt[si[c]]; o_ = offc[c]; dn = np.abs(T[c] - nom) / Wn
        sw = float(stress[i]); cs_ = np.where(hit[si[c]] & ~o_, 0., np.where((w >= 1.4) & ~o_, 3., 7.)) + .8 * dn
        cu_ = np.where(o_, .6, .5 * (1 - np.minimum(w, 3.) / 3) + .12) + .3 * dn; cn = sw * cs_ + (1 - sw) * cu_
        if 'tpen' in G: cn = cn + (1 - .85 * sw) * (G['tpen'][si[c]] + np.where(o_, .5, 0.))
        if bars and (i == 0 or brk[i]):
            s = si[c] % N; cn = cn + np.where(o_, 2., np.where(s == 0, 0., np.where(s % (N // 4) == 0, .6, 1.4)))
        cand.append(c); Cn.append(cn)
    INF = 1e12; C = np.full((len(cand[0]), RM + 1), INF); C[:, 0] = Cn[0]; BP = []
    for i in range(1, n):
        c0, c1 = cand[i - 1], cand[i]; dO = T[c1][:, None] - T[c0][None, :]; dS = max((tv[i] - tv[i - 1]) * r, .04); ratio = dO / dS
        if brk[i]:
            valid = (ratio >= .55) & (ratio <= 2.6) & (dO >= .10); M = np.where(valid, .15 * lam * (ratio - 1) ** 2, INF); S = np.zeros_like(valid)
            hole = G['hole'].astype(float); cs = np.concatenate([[0.], np.cumsum(hole)]); a_ = si[c0][None, :]; b_ = si[c1][:, None]; hf = np.where(b_ > a_, (cs[b_] - cs[a_]) / np.maximum(b_ - a_, 1), 0.)
            M = M + 1.2 * (1 - hf)
        else:
            valid = (np.abs(ratio - 1) <= L) & (dO >= .06); M = np.where(valid, lam * (ratio - 1) ** 2, INF); S = np.abs(ratio - 1) > .05
        nC = np.full((len(c1), RM + 1), INF); bp = np.zeros((len(c1), RM + 1, 2), int)
        for rn, (rp_list, cond) in enumerate([(tuple(range(RM + 1)), ~S)] + [((k - 1,), S) for k in range(1, RM + 1)]):
            for rp in rp_list:
                tot = np.where(cond, M + C[:, rp][None, :], INF); j = tot.argmin(1); v = tot[np.arange(len(c1)), j]; b = v < nC[:, rn]
                nC[b, rn] = v[b]; bp[b, rn, 0] = j[b]; bp[b, rn, 1] = rp
        nC = nC + Cn[i][:, None]; C = np.minimum(nC, INF); BP.append(bp)
    j, rr = np.unravel_index(int(np.argmin(C)), C.shape); tot = float(C[j, rr]); sel = [j]; st = [rr]
    for bp in reversed(BP):
        j0, r0 = bp[sel[-1], st[-1]]; sel.append(int(j0)); st.append(int(r0))
    sel = sel[::-1]; o = np.array([T[cand[i][sel[i]]] for i in range(n)]); sl = np.array([si[cand[i][sel[i]]] for i in range(n)]); return o, sl, tot


def stretch_stats(tv, o, brk, r):
    """доли растяжки по соседним слогам внутри фразы, макс. подряд растянутых (>5 %), фразы"""
    n = len(tv); rat = []; run = 0; mrun = 0; ph = []; cur = [0]
    for i in range(1, n):
        if brk[i]: ph.append(cur); cur = [i]; run = 0; continue
        cur.append(i); q = (o[i] - o[i - 1]) / (max(tv[i] - tv[i - 1], 1e-3) * r); rat.append(q)
        if abs(q - 1) > .05: run += 1; mrun = max(mrun, run)
        else: run = 0
    ph.append(cur); pr = [abs((o[p[-1]] - o[p[0]]) / ((tv[p[-1]] - tv[p[0]]) * r) - 1) for p in ph if len(p) > 3 and tv[p[-1]] - tv[p[0]] > .6]; dev = np.abs(np.array(rat) - 1)
    return dict(word_max=round(float(dev.max()), 3), word_mean=round(float(dev.mean()), 3), run_max=int(mrun), phrase_max=round(float(max(pr) if pr else 0.), 3), n_phrases=len(ph),
                share_stretched=round(float((dev > .05).mean()), 2), ratio_min=round(float(min(rat)), 3), ratio_max=round(float(max(rat)), 3))


def plan(nuc, G, t_first, pause=.25, rs=None, log=lambda *a: None, pct=70.):
    tv = np.array([q['t'] for q in nuc]); st = stress_of(nuc, pct); sc = np.array([q['score'] for q in nuc]); rk = np.argsort(np.argsort(sc)) / max(len(sc) - 1, 1)
    sw = np.clip((rk - SWLO) / (SWHI - SWLO), 0, 1); en = np.array([q['e'] for q in nuc])
    brk = np.zeros(len(tv), bool)
    for i in range(1, len(tv)):
        if tv[i] - en[i - 1] > pause: brk[i] = True
    rs = rs if rs is not None else np.arange(RRANGE[0], RRANGE[1] + .01, .02); best = None
    for r in rs:
        for lam in (40., 150., 600., 2400.):
            o, sl, tot = dp(tv, sw, brk, G, t_first, r, lam=lam)
            ss = stretch_stats(tv, o, brk, r)
            if ss['phrase_max'] <= PLIM and ss['run_max'] <= RUNMAX: break
        cost = tot + 9 * abs(np.log(r)) * len(tv) / 10 + (50 if ss['phrase_max'] > PLIM else 0)
        if best is None or cost < best[0]: best = (cost, r, o, sl, lam, ss)
    cost, r, o, sl, lam, ss = best; hit = np.isin(G['kind'][sl], (1, 2))
    return dict(r=float(r), o=o, slots=sl, tv=tv, stress=st, sw=sw, brk=brk, lam=lam, stats=ss, planned_hits=round(float(hit[st].mean()), 3), planned_all=round(float((G['W'][sl] >= 1.2).mean()), 3), cost=float(cost))


# ---------------- шаблоны флоу (tools/flow_templates.json, из готовых песен: flow_extract.py / flow_build.py) ----------------
TPL_PATH = os.path.join(ROOT, 'tools', 'flow_templates.json'); FLOWPEN = 1.1; WSCALE = .35; HITW = 120.


def load_templates(path=None):
    d = json.load(open(path or TPL_PATH)); return {t['id']: t for t in d['templates']}


def flow_grid(G, sched, alpha=.5, pen=None, wb=1.):
    """карта слотов для ПЛАНА (G для независимой проверки не трогаем): шаблоны на 2-тактовых блоках sched=[(такт_начала_блока, шаблон)].
    Слот шаблона -> слот бита (сетка 16/12 по доле такта); ударный слог шаблона -> ближайший реальный кик/снейр в ±2 слотах (с лид/лаг-смещением шаблона * alpha),
    иначе слот шаблона с бонусом; прочие слоты — штраф `tpen`; паузы шаблона (>=3 слотов) -> «дыры» бита. Смещение мс слота шаблона * alpha (клип ±25 мс)."""
    pen = FLOWPEN if pen is None else pen; Gp = {k: (v.copy() if isinstance(v, np.ndarray) else v) for k, v in G.items() if k != 'D'}; N = G['N']; n = len(G['T']); kind = G['kind']
    Gp['W'] = G['W'] * WSCALE; Gp['tpen'] = np.zeros(n); covered = np.zeros(n, bool); hole = np.zeros(n, bool); nominal = G['t0'] + np.arange(n) * G['step']
    for b0, tp in sched:
        Nt = tp['grid']; sl = tp['slots']
        def gslot(s):
            bi = b0 + s // Nt; pos = s % Nt; gp = int(round(pos * N / Nt))
            if gp >= N: bi += 1; gp = 0
            return bi * N + gp
        gs = [gslot(s) for s in sl]; a = b0 * N; b = min(n, (b0 + 2) * N)
        if a >= n: continue
        covered[a:b] = True; Gp['tpen'][a:b] = pen; hole[a:b] = False
        for j, g in enumerate(gs):
            if g < 0 or g >= n: continue
            strong = bool(tp['strong'][j]); hitx = tp['hit'][j] in ('k', 's')
            if strong or hitx:
                cands = [q for q in range(max(0, g - 2), min(n, g + 3)) if kind[q] in (1, 2)]
                if cands:
                    q = min(cands, key=lambda q: (abs(q - g), q)); Gp['tpen'][q] = 0.; Gp['W'][q] += 2.6 * wb; ho = tp['hit_off_ms'][j]
                    if ho is not None: Gp['T'][q] = G['T'][q] + alpha * float(np.clip(ho, -25, 25)) / 1000.
                    Gp['tpen'][g] = min(Gp['tpen'][g], .35); Gp['W'][g] += 1.0 * wb; continue
                Gp['tpen'][g] = 0.; Gp['W'][g] += 1.6 * wb
            else:
                Gp['tpen'][g] = 0.; Gp['W'][g] += 2.0 * wb
            if kind[g] not in (1, 2): Gp['T'][g] = G['T'][g] + alpha * float(np.clip(tp['off_ms'][j], -25, 25)) / 1000.
        for p0, p1 in tp['pauses']:
            if p1 - p0 >= 3:
                x0 = gslot(p0); x1 = gslot(min(p1, 2 * Nt) - 1) + 1; hole[max(x0, 0):min(x1, n)] = True
    Gp['hole'] = np.where(covered, hole, G['hole']); Gp['flow_tpl'] = [tp['id'] for _, tp in sched]; return Gp


def make_sched(vb, hook_bar, n_bars, vtpls, htpls):
    """блоки по 2 такта: куплет с такта vb, хук с такта hook_bar; шаблоны в блоках чередуются по списку"""
    S = []; hb = hook_bar if hook_bar is not None else 10 ** 6; i = 0
    for b in range(vb, min(hb, n_bars), 2): S.append((b, vtpls[i % len(vtpls)])); i += 1
    if hook_bar is not None:
        lst = htpls or vtpls; i = 0
        for b in range(hb, n_bars, 2): S.append((b, lst[i % len(lst)])); i += 1
    return S


def choose_flow(nuc, G, starts, spec, regions, alpha=.5, log=lambda *a: None, pct=70., pen=None, wb=1.):
    """spec: 'ID' | 'ID1,ID2' (чередование) | 'auto'. regions = dict(vb=такт начала куплета в окне, hook_bar=такт хука или None, n_bars).
    auto: лучший одиночный шаблон куплета по DP-стоимости, затем хука, затем пары чередования (A,X). -> (Gp, info)"""
    TP = load_templates(); pool = None
    if spec.startswith('auto:') or (':' in spec and not spec.startswith('auto')):   # 'auto:ace' — выбор только среди шаблонов источника (префикс поля src: ace -> ace_sung)
        pool = spec.split(':', 1)[1].strip().lower(); spec = 'auto'; TP = {i: t for i, t in TP.items() if t['src'].lower().startswith(pool)}
        if not TP: raise SystemExit('нет шаблонов источника ' + pool)
    vb, hb, nb = regions['vb'], regions.get('hook_bar'), regions['n_bars']; rs = np.arange(.84, 1.2, .08)
    def cost(vt, ht):
        Gp = flow_grid(G, make_sched(vb, hb, nb, vt, ht), alpha, pen, wb); best = min((plan(nuc, Gp, tf, rs=rs, pct=pct) for tf in starts), key=lambda P: P['cost']); return best['cost'] - HITW * best['planned_hits'], Gp
    verse_ids = [i for i, t in TP.items() if t['kind'] == 'verse']; hook_ids = [i for i, t in TP.items() if t['kind'] == 'hook']
    if spec != 'auto':
        ids = [x.strip() for x in spec.split(',')]; tps = [TP[i] for i in ids]; vt = [t for t in tps if t['kind'] == 'verse'] or tps; ht = [t for t in tps if t['kind'] == 'hook'] or None
        c, Gp = cost(vt, ht); return Gp, dict(mode='fixed', ids=ids, cost=round(c, 1))
    res = {i: cost([TP[i]], None)[0] for i in verse_ids}; va = min(res, key=res.get); log('  flow: куплет', va, {k: round(v) for k, v in res.items()})
    ha = None; rh = {}
    if hb is not None and hook_ids:
        rh = {i: cost([TP[va]], [TP[i]])[0] for i in hook_ids}; ha = min(rh, key=rh.get); log('  flow: хук', ha, {k: round(v) for k, v in rh.items()})
    c0 = res[va] if ha is None else rh[ha]; pair = None; rp = {i: cost([TP[va], TP[i]], [TP[ha]] if ha else None)[0] for i in verse_ids if i != va}
    if rp:
        pb = min(rp, key=rp.get)
        if rp[pb] < c0 * .97: pair = pb
    vt = [TP[va]] + ([TP[pair]] if pair else []); ht = [TP[ha]] if ha else None; c, Gp = cost(vt, ht)
    return Gp, dict(mode='auto', pool=pool, pen=pen, wb=wb, verse=[t['id'] for t in vt], hook=ha, cost=round(c, 1), verse_costs={k: round(v, 1) for k, v in res.items()})


# ---------------- рендер ----------------
def rb_map(x, K, dend, out, sr=SR):
    """rubberband R2 (без --fine) по карте K = [(src_c, dst_c), ...] в секундах"""
    tmp = out + '.in.wav'; sf.write(tmp, x, sr, subtype='FLOAT'); mp = out + '.map'; open(mp, 'w').write(''.join('%d %d\n' % (int(round(a * sr)), int(round(b * sr))) for a, b in K))
    subprocess.run(['rubberband', '-q', '-2', '-F', '--timemap', mp, '-D', '%.5f' % dend, tmp, out], check=True, capture_output=True)
    y = sf.read(out)[0].astype(np.float32)
    for f in (tmp, mp, out): os.remove(f)
    return y


def render(x, P, out_len, t_lead=.30, adj=None, minstep=.05):
    """x — сухой голос (моно, SR). Возвращает (сигнал длины out_len, t_place) где слог i стоит в o_i. adj — поправки к o (closed-loop)"""
    tv = P['tv']; o = P['o'].copy() + (adj if adj is not None else 0.); s0 = max(0., tv[0] - t_lead); xs = x[int(s0 * SR):]; lead = tv[0] - s0; dur = len(xs) / SR
    for i in range(1, len(o)):
        if o[i] < o[i - 1] + minstep: o[i] = o[i - 1] + minstep
    t_place = o[0] - lead; K = [(0., 0.)] + [(tv[i] - s0, o[i] - t_place) for i in range(len(tv))]
    dend = K[-1][1] + (dur - K[-1][0]); K2 = [K[0]]
    for a, b in K[1:]:
        if a > K2[-1][0] + 1e-4 and b > K2[-1][1] + 1e-4: K2.append((a, b))
    y = rb_map(xs, K2, dend, os.path.join('/tmp', 'vg_%d.wav' % os.getpid()))
    z = np.zeros(out_len, np.float32); i0 = int(round(t_place * SR)); a = max(0, -i0); m = min(len(y) - a, out_len - max(i0, 0))
    if m > 0: z[max(i0, 0):max(i0, 0) + m] = y[a:a + m]
    return z, o


def baseline(x, nuc, G, t_first, r, out_len):
    """«до»: глобальный темп r, без подгонки слогов; фаза выбрана перебором сдвига по доле такта, чтобы ударные слоги чаще попадали в слоты (честный baseline)"""
    tv = np.array([q['t'] for q in nuc]); st = stress_of(nuc); hits = G['hits']; best = (-1, 0.)
    for sh in np.arange(-G['bar'] / 2, G['bar'] / 2, .005):
        t = t_first + (tv - tv[0]) * r + sh; d = np.abs(t[:, None] - hits[None]).min(1); sc = float((d[st] < .02).mean())
        if sc > best[0]: best = (sc, sh)
    sh = best[1]; s0 = max(0., tv[0] - .3); xs = x[int(s0 * SR):]; dur = len(xs) / SR
    K = [(0., 0.), (dur, dur * r)]; y = rb_map(xs, K, dur * r, '/tmp/vgb_%d.wav' % os.getpid()); z = np.zeros(out_len, np.float32); i0 = int(round((t_first + sh - (tv[0] - s0) * r) * SR)); a = max(0, -i0); m = min(len(y) - a, out_len - max(i0, 0))
    if m > 0: z[max(i0, 0):max(i0, 0) + m] = y[a:a + m]
    return z, sh


# ---------------- независимые метрики ----------------
def measure(y, G, nuc_src=None, alt_bias=0., pct=70., tol=(.020, .040)):
    """готовое аудио -> детектор B (метка гласной) со СВОИМ выбором ударных (top-30 % по баллу) и детектор C (rapfit, с поправкой alt_bias, найденной на сухом исходнике)"""
    hits = G['hits']; res = {}
    for name, nuc in (('B', vowel_onsets(y)), ('C', find_nuc_alt(y))):
        if not nuc: res[name] = {}; continue
        t = np.array([q['t'] for q in nuc]) - (alt_bias if name == 'C' else 0.); st = stress_of(nuc, pct); d = np.abs(t[:, None] - hits[None]).min(1); sl = np.abs(t[:, None] - G['T'][None]).min(1)
        res[name] = dict(n=len(t), stressed=int(st.sum()), on20=round(float((d[st] < tol[0]).mean()), 3), on40=round(float((d[st] < tol[1]).mean()), 3), all_slot20=round(float((sl < tol[0]).mean()), 3),
                         all_slot40=round(float((sl < tol[1]).mean()), 3), med_abs_ms=round(float(np.median(d[st]) * 1000), 1))
    return res


def alt_bias(x):
    """систематическое смещение детектора C относительно B на сухом исходнике (разные определения метки: −6 дБ до пика и макс. рост): медиана по парным слогам"""
    b = vowel_onsets(x); c = find_nuc_alt(x); tb = np.array([q['t'] for q in b]); tc = np.array([q['t'] for q in c]); dd = []
    for t in tb:
        j = np.abs(tc - t).argmin()
        if abs(tc[j] - t) < .06: dd.append(tc[j] - t)
    return float(np.median(dd)) if len(dd) > 10 else 0.


def voice_quality(x, sr=SR):
    """HNR по кадрам (нормированная автокорреляция), центроид — по озвончённым кадрам; для «резины» до/после"""
    x = librosa.resample(np.asarray(x, np.float32), orig_sr=sr, target_sr=DSR) if sr != DSR else x; fl = 640; H = 160; hn = []; ce = []
    sp = np.abs(librosa.stft(x, n_fft=1024, hop_length=H)); fq = librosa.fft_frequencies(sr=DSR, n_fft=1024); en = (sp ** 2).sum(0)
    for i in range(0, len(x) - fl, H):
        fr = x[i:i + fl] * np.hanning(fl)
        if (fr ** 2).mean() < 10 ** (-48 / 10) * .01: continue
        ac = np.correlate(fr, fr, 'full')[fl - 1:]; ac = ac / (ac[0] + 1e-12); lo, hi = DSR // 450, DSR // 80; r = ac[lo:hi].max()
        if r > .45: hn.append(10 * np.log10(r / (1 - min(r, .995)))); j = min(i // H, sp.shape[1] - 1); ce.append(float((sp[:, j] * fq).sum() / (sp[:, j].sum() + 1e-9)))
    return dict(hnr_db=round(float(np.median(hn)), 1) if hn else None, centroid=round(float(np.mean(ce)), 0) if ce else None, voiced_frames=len(hn))


def run(x, G, t_first, out_len, log=print, iters=2, pct=70., flow=None):
    """полный цикл: детектор -> план -> рендер -> closed-loop (по остаточной ошибке рендера) -> независимые метрики. -> (голос, отчёт)"""
    nuc = vowel_onsets(x); starts = list(t_first) if isinstance(t_first, (list, tuple, np.ndarray)) else [t_first]; Ps = [plan(nuc, G, tf, pct=pct) for tf in starts]; finfo = None
    if flow:
        base_cost = min(q['cost'] for q in Ps); Gp, finfo = choose_flow(nuc, G, starts, flow['spec'], flow['regions'], flow.get('alpha', .5), log=log, pct=pct, pen=flow.get('pen'), wb=flow.get('wb', 1.)); Ps = [plan(nuc, Gp, tf, pct=pct) for tf in starts]; finfo['base_cost'] = round(float(base_cost), 1)
    P = min(Ps, key=lambda q: q['cost']); t_first = starts[[id(q) for q in Ps].index(id(P))]; bias = alt_bias(x)
    log('  слогов %d, ударных %d, r=%.2f, план: ударные на кик/снейр %.0f %%, стат %s' % (len(nuc), int(P['stress'].sum()), P['r'], 100 * P['planned_hits'], P['stats']))
    b, sh = baseline(x, nuc, G, t_first, P['r'], out_len); rep = dict(t_first=round(float(t_first), 3), syl=len(nuc), stressed=int(P['stress'].sum()), r=round(P['r'], 3), lam=P['lam'], flow=G['flow'], grid=G['N'], swing={str(k): round(v, 2) for k, v in G['swing'].items()},
                                                                       stretch=P['stats'], planned_hits=P['planned_hits'], planned_all=P['planned_all'], alt_bias_ms=round(bias * 1000, 1))
    if finfo: rep['flow_template'] = finfo
    rep['before'] = measure(b, G, alt_bias=bias, pct=pct); rep['quality_before'] = voice_quality(b)
    adj = np.zeros(len(P['o'])); y = None
    for it in range(iters + 1):
        y, o = render(x, P, out_len, adj=adj)
        if it == iters: break
        lm = local_landmarks(y, o); e = lm - o; ok = ~np.isnan(e); bias_r = float(np.median(e[ok])) if ok.sum() > 5 else 0.
        adj = adj - np.where(ok, np.clip(e, -.05, .05), 0.) * .9
        rep.setdefault('closed_loop', []).append(dict(found=round(float(ok.mean()), 2), bias_ms=round(bias_r * 1000, 1), mae_ms=round(float(np.nanmean(np.abs(e)) * 1000), 1)))
    rep['after'] = measure(y, G, alt_bias=bias, pct=pct); rep['quality_after'] = voice_quality(y)
    det = vowel_onsets(y); td = np.array([q['t'] for q in det]); hits = G['hits']; st = P['stress']; got = []
    for i, t in enumerate(o):
        j = np.abs(td - t).argmin() if len(td) else -1; got.append(td[j] if j >= 0 and abs(td[j] - t) < .06 else np.nan)
    got = np.array(got); ok = ~np.isnan(got); d = np.abs(np.where(ok, got, 1e3)[:, None] - hits[None]).min(1)
    lmf = local_landmarks(y, o); okl = ~np.isnan(lmf); dl = np.abs(np.where(okl, lmf, 1e3)[:, None] - hits[None]).min(1)
    rep['planned_local'] = dict(found=round(float(okl.mean()), 3), on20=round(float((dl[st] < .02).mean()), 3), on40=round(float((dl[st] < .04).mean()), 3), mae_ms=round(float(np.nanmean(np.abs(lmf - o)) * 1000), 1))
    rep['planned_realized'] = dict(found=round(float(ok.mean()), 3), on20=round(float((d[st] < .02).mean()), 3), on40=round(float((d[st] < .04).mean()), 3), on20_found=round(float((d[st & ok] < .02).mean()), 3), n=int(st.sum()))
    return y, rep, dict(P=P, o=o)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--beat'); ap.add_argument('--vox'); ap.add_argument('--out'); ap.add_argument('--t0', type=float, default=0.); ap.add_argument('--t1', type=float, default=40.)
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True); ev = json.load(open(os.path.join(a.beat, 'beat_events.json'))); bpm = ev['bpm']
    G = slot_map(ev, bpm, 0., a.t1); x = librosa.load(a.vox, sr=SR, mono=True)[0]; y, rep, _ = run(x, G, a.t0 + 2 * G['bar'], int(a.t1 * SR))
    sf.write(os.path.join(a.out, 'vox_fit.wav'), y, SR, subtype='PCM_24'); json.dump(rep, open(os.path.join(a.out, 'grid_report.json'), 'w'), indent=1); print(json.dumps(rep))
