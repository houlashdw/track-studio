#!/usr/bin/env python3
"""Статистика флоу и библиотека шаблонов из разборов flow_extract (без текстов и слов: только слоты, смещения, длины, паузы, привязка к кик/снейр).
python3 tools/flow_build.py OUT.json WORK1.json[:имя_типа] WORK2.json ...   (WORK = результат flow_extract.py analyze / analyze_ev)"""
import os, sys, json
import numpy as np
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KIND_NAMES = {'gem': 'gemini_song', 't2': 'minimax_rap', 'ace': 'ace_sung'}


def bar_kinds(d):
    """по тактам: 'hook' (громкий инструментал >= −6 дБ от p95), 'verse' (остальное с битом), 'nobeat' (инструментал тише −30 дБ) ; для источников с секциями — из них"""
    g = d['grid']; bar = g['step'] * 16; nb = d['nbars']
    if d.get('secs'):
        k = []
        for b in range(nb):
            c = g['bar0'] + (b + .5) * bar; nm = 'nobeat'
            for s in d['secs']:
                if s['t0'] <= c < s['t1']: nm = s['name'] if s['name'] in ('verse', 'hook') else 'nobeat'
            k.append(nm)
        return k
    db = 20 * np.log10(np.array(d['bar_rms']) + 1e-9); db = db - np.percentile(db, 95); k = np.where(db < -30, 0, np.where(db >= -6, 2, 1))
    sm = np.array([int(np.median(k[max(0, i - 1):i + 2])) for i in range(len(k))]); return [('nobeat', 'verse', 'hook')[v] for v in sm]


def table(d, syl, kinds, pct=70.):
    """слоги -> позиции: такт, слот (float, 1/16), остаток от слота (мс), ударность, привязка к кик/снейр/хэт (±30 мс), знаковое смещение к ближайшему удару"""
    g = d['grid']; st = g['step']; bar0 = g['bar0']; t = np.array([s['t'] for s in syl]); sc = np.array([s['score'] for s in syl]); e = np.array([s['e'] for s in syl]); du = np.array([s['dur'] for s in syl])
    q = (t - bar0) / st; b = np.floor(q / 16).astype(int); pos = q - 16 * b; strong = sc >= np.percentile(sc, pct)
    K = np.array([x[0] for x in d['ev']['kick']]); S = np.array([x[0] for x in d['ev']['snare']]); H = np.array([x[0] for x in d['ev']['hat']])
    def near(A):
        if not len(A): return np.full(len(t), 9.), np.zeros(len(t))
        j = np.abs(A[None] - t[:, None]).argmin(1); return np.abs(A[j] - t), t - A[j]
    dk, sk = near(K); ds, ss = near(S); dh, sh_ = near(H); tag = np.where(dk < .03, 'k', np.where(ds < .03, 's', np.where(dh < .03, 'h', '-')))
    off = (q - np.round(q)) * st * 1000; kd = np.where(dk <= ds, dk, ds); ksign = np.where(dk <= ds, sk, ss)
    ok = np.array([0 <= bb < len(kinds) and kinds[bb] != 'nobeat' for bb in b]); kind = np.array([kinds[bb] if 0 <= bb < len(kinds) else 'nobeat' for bb in b])
    return dict(t=t, q=q, bar=b, pos=pos, strong=strong, tag=tag, off=off, ok=ok, kind=kind, dk=dk, ds=ds, dh=dh, kd=kd, ksign=ksign, e=e, du=du, st=st, score=sc)


def triplet_bars(T, nb):
    """такт триольный, если сетка 1/12 ложится лучше 1/16 (>=4 слога)"""
    out = {}
    for b in range(nb):
        m = T['bar'] == b
        if m.sum() < 4: continue
        p = T['pos'][m]; e16 = np.abs(p - np.round(p)).mean(); p3 = p * .75; e12 = np.abs(p3 - np.round(p3)).mean() / .75
        out[b] = bool(e12 < .75 * e16 and e16 * T['st'] * 1000 > 18)
    return out


def stats_for(T, kind, nb):
    m = T['ok'] & (T['kind'] == kind)
    if m.sum() < 8: return None
    pos = np.round(T['pos'][m]).astype(int) % 16; hist = np.bincount(pos, minlength=16) / m.sum(); bars = sorted(set(T['bar'][m].tolist())); spb = [int(((T['bar'] == b) & m).sum()) for b in bars]
    tg = T['tag'][m]; stg = T['strong'][m]; kd = T['kd'][m]; sg = T['ksign'][m]; near_hit = kd < .06; res = {}
    res['syl'] = int(m.sum()); res['bars'] = len(bars); res['syl_per_bar_mean'] = round(float(np.mean(spb)), 2); res['syl_per_bar_median'] = float(np.median(spb)); res['syl_per_bar_p10_p90'] = [float(np.percentile(spb, 10)), float(np.percentile(spb, 90))]
    res['slot_hist16'] = [round(float(x), 3) for x in hist]; res['strong_beats_share'] = round(float(hist[[0, 4, 8, 12]].sum()), 3)
    res['on_slot20'] = round(float((np.abs(T['off'][m]) < 20).mean()), 3); res['on_slot40'] = round(float((np.abs(T['off'][m]) < 40).mean()), 3)
    res['on_kick'] = round(float((tg == 'k').mean()), 3); res['on_snare'] = round(float((tg == 's').mean()), 3); res['on_hat_only'] = round(float((tg == 'h').mean()), 3); res['miss'] = round(float((tg == '-').mean()), 3)
    res['strong_on_kick_snare_30ms'] = round(float(np.isin(tg[stg], ('k', 's')).mean()), 3); res['strong_on_kick_snare_20ms'] = round(float((kd[stg] < .02).mean()), 3)
    res['offset_to_hit_ms_median'] = round(float(np.median(sg[near_hit]) * 1000), 1) if near_hit.sum() > 5 else None
    res['offset_to_hit_ms_p25_p75'] = [round(float(np.percentile(sg[near_hit], 25) * 1000), 1), round(float(np.percentile(sg[near_hit], 75) * 1000), 1)] if near_hit.sum() > 5 else None
    off = T['off'][m]; odd = (pos % 2 == 1); res['swing_odd16_off_ms'] = round(float(np.median(off[odd])), 1) if odd.sum() > 5 else None; res['even16_off_ms'] = round(float(np.median(off[~odd])), 1)
    dur = np.minimum(T['e'] - T['t'], 1.0)[m] / T['st']; res['dur_slots_median'] = round(float(np.median(dur)), 2)
    # повтор: схожесть заполнения соседних тактов и тактов через 2
    occ = {b: set(np.round(T['pos'][(T['bar'] == b) & m]).astype(int) % 16) for b in bars}; r1 = [len(occ[b] ^ occ[b + 1]) <= 3 for b in bars if b + 1 in occ]; r2 = [len(occ[b] ^ occ[b + 2]) <= 3 for b in bars if b + 2 in occ]
    res['repeat_next_bar'] = round(float(np.mean(r1)), 2) if r1 else None; res['repeat_2bars'] = round(float(np.mean(r2)), 2) if r2 else None
    return res


def line_stats(T, kinds, pause=.25):
    """строки (разрыв > pause): длина в тактах и слогах, слот начала/конца в такте, паузы в тактах"""
    t = T['t']; e = T['e']; ok = T['ok']; idx = np.where(ok)[0]; lines = []; cur = [idx[0]] if len(idx) else []
    for i in idx[1:]:
        if t[i] - e[cur[-1]] > pause or T['bar'][i] - T['bar'][cur[-1]] > 2: lines.append(cur); cur = [i]
        else: cur.append(i)
    if cur: lines.append(cur)
    return lines


def windows(T, kinds, nb, trip):
    """2-тактовые окна: сигнатура слотов (на 16/окно или 12/такт), ударность, смещения, привязка, длительности"""
    W = []
    for b in range(nb - 1):
        k0, k1 = kinds[b], kinds[b + 1]
        if k0 != k1 or k0 == 'nobeat': continue
        m = ((T['bar'] == b) | (T['bar'] == b + 1)) & T['ok']; n = int(m.sum())
        if n < 3 or n > 16: continue
        tr = bool(trip.get(b, False) and trip.get(b + 1, False)); N = 12 if tr else 16
        pos = T['pos'][m] + 16 * (T['bar'][m] - b); sl = np.round(pos * (N / 16.)).astype(int) if True else None
        if len(set(sl.tolist())) < n - 1: continue
        mo = float(np.abs(T['off'][m]).mean())
        if mo > 32: continue
        W.append(dict(mo=mo, b=b, kind=k0, N=N, tr=tr, sl=sl, q=pos, off=T['off'][m], strong=T['strong'][m], tag=T['tag'][m], hoff=np.where(T['kd'][m] < .04, T['ksign'][m] * 1000, np.nan), dur=np.minimum(T['e'][m] - T['t'][m], 1.0) / T['st'], n=n, idx=np.where(m)[0]))
    return W


def wdist(a, b):
    if a['N'] != b['N']: return 99
    return len(set(a['sl'].tolist()) ^ set(b['sl'].tolist()))


def cluster(W, thr_f=.28):
    """leader-кластеризация по симметрической разности слотов; медоид = шаблон"""
    C = []
    for w in sorted(W, key=lambda x: -x['n']):
        for c in C:
            thr = max(2, int(round(thr_f * (w['n'] + len(c['m'][0]['sl'])) / 2)))
            if wdist(w, c['m'][0]) <= thr and abs(w['n'] - c['m'][0]['n']) <= 2: c['m'].append(w); break
        else: C.append(dict(m=[w]))
    for c in C:
        if len(c['m']) > 2:
            D = np.array([[wdist(a, b) for b in c['m']] for a in c['m']]); c['m'] = [c['m'][int(D.sum(1).argmin())]] + [x for j, x in enumerate(c['m']) if j != int(D.sum(1).argmin())]
    return C


def make_template(c, src, kind, tid):
    """шаблон = медоид + медианы по участникам: слоты 16-й (или 12-й), смещения мс, длительности в слотах, ударность голосованием, привязка (k/s/h/-) голосованием, паузы"""
    rep = c['m'][0]; N = rep['N']; nsl = 2 * N; slots = sorted(set(rep['sl'].tolist())); sl_set = slots
    off = []; dur = []; strong = []; tag = []; hoff = []; sup = len(c['m'])
    for s in sl_set:
        o = []; d = []; st = []; tg = []; ho = []
        for w in c['m']:
            j = np.where(w['sl'] == s)[0]
            if len(j): j = j[0]; o.append(w['off'][j]); d.append(w['dur'][j]); st.append(w['strong'][j]); tg.append(w['tag'][j]); ho.append(w['hoff'][j])
        off.append(round(float(np.median(o)), 1) if o else 0.); dur.append(round(float(np.clip(np.median(d), .5, 8) if d else 1.), 2)); strong.append(int(np.mean(st) >= .5) if st else 0)
        tg = [x for x in tg if x != '-'] or ['-']; tag.append(max(set(tg), key=tg.count)); ho = [x for x in ho if not np.isnan(x)]; hoff.append(round(float(np.median(ho)), 1) if ho else None)
    # паузы: разрывы между слогами >= 3 слотов (после учёта длительности слога)
    pauses = []
    for i in range(len(sl_set) - 1):
        gap = sl_set[i + 1] - sl_set[i] - min(dur[i], 8)
        if sl_set[i + 1] - sl_set[i] >= 3 and gap >= 1.5: pauses.append([int(sl_set[i] + max(1, round(dur[i]))), int(sl_set[i + 1])])
    if sl_set[0] >= 2: pauses.insert(0, [0, int(sl_set[0])])
    if nsl - sl_set[-1] >= 3: pauses.append([int(sl_set[-1] + max(1, round(dur[-1]))), nsl])
    n = len(sl_set); spb = round(n / 2., 2); bar_cnt = [int(sum(1 for s in sl_set if s // N == k)) for k in (0, 1)]
    dd = np.diff(sl_set); flow = 'triplet' if N == 12 else ('stopstart' if (np.mean(dd >= 4) > .5) else ('dense' if spb >= 7 else 'straight'))
    return dict(id=tid, kind=kind, bars=2, grid=N, n=n, spb=spb, per_bar=bar_cnt, src=KIND_NAMES.get(src, src), support=sup, slots=[int(s) for s in sl_set], off_ms=off, dur_slots=dur, strong=strong, hit=tag, hit_off_ms=hoff, pauses=pauses, flow=flow)


def select(C, kind, src, want, maxbin=3):
    """разнообразие: сортировка по поддержке, жёсткая разница слотов с уже взятыми, не больше maxbin на корзину «слогов на такт»"""
    cand = sorted([c for c in C if len(c['m'][0]['sl']) >= 3], key=lambda c: -(len(c['m']) * (1 + .1 * min(c['m'][0]['n'], 14)) * (1 - c['m'][0]['mo'] / 60.)))
    chosen = []; bins = {}
    for c in cand:
        rep = c['m'][0]; spb = int(round(rep['n'] / 2.)); 
        if bins.get((rep['N'], spb), 0) >= maxbin: continue
        if any(wdist(rep, o['m'][0]) < max(4, .33 * rep['n']) for o in chosen if o['m'][0]['N'] == rep['N']): continue
        chosen.append(c); bins[(rep['N'], spb)] = bins.get((rep['N'], spb), 0) + 1
        if len(chosen) >= want: break
    return chosen


def main():
    out = sys.argv[1]; srcs = []
    for a in sys.argv[2:]:
        p, _, nm = a.partition(':'); d = json.load(open(p)); nm = nm or d['name']; srcs.append((nm, d))
    allW = {'verse': [], 'hook': []}; STATS = {}; META = []
    for nm, d in srcs:
        kinds = bar_kinds(d); nb = d['nbars']; takes = [d['syl']] + d.get('syl_extra', []); g = d['grid']
        META.append(dict(id=KIND_NAMES.get(nm, nm), bpm=round(g['bpm'], 2), bars=nb, takes=len(takes), syl=[len(t) for t in takes], grid_res=round(g['res'], 2), kinds={k: kinds.count(k) for k in set(kinds)}, snare_slots=g['snare_slots']))
        STATS[KIND_NAMES.get(nm, nm)] = {}
        for ti, syl in enumerate(takes):
            T = table(d, syl, kinds); trip = triplet_bars(T, nb)
            for kd_ in ('verse', 'hook'):
                s = stats_for(T, kd_, nb)
                if s and ti == 0: STATS[KIND_NAMES.get(nm, nm)][kd_] = s
            ls = line_stats(T, kinds)
            if ti == 0:
                ln = [(T['bar'][l[-1]] - T['bar'][l[0]] + 1, len(l), int(round(T['pos'][l[0]])) % 16, int(round(T['pos'][l[-1]])) % 16) for l in ls if len(l) >= 2]
                STATS[KIND_NAMES.get(nm, nm)]['lines'] = dict(n=len(ln), bars_median=float(np.median([x[0] for x in ln])), syl_median=float(np.median([x[1] for x in ln])), start_slot_hist=np.bincount([x[2] for x in ln], minlength=16).tolist(), end_slot_hist=np.bincount([x[3] for x in ln], minlength=16).tolist())
                STATS[KIND_NAMES.get(nm, nm)]['triplet_bar_share'] = round(float(np.mean(list(trip.values()))), 2) if trip else 0.
            for w in windows(T, kinds, nb, trip): w['src'] = nm; allW[w['kind']].append(w)
    TPL = []; PROG = []
    for kind, want in (('verse', 12), ('hook', 7)):
        sel = []; pref = 'v' if kind == 'verse' else 'h'
        # отбор по источникам (разнообразие), затем общий
        bysrc = {}
        for w in allW[kind]: bysrc.setdefault(w['src'], []).append(w)
        for nm in bysrc:
            C = cluster(bysrc[nm]); sel += [(nm, c) for c in select(C, kind, nm, want)]
        per = {nm: [c for n2, c in sel if n2 == nm] for nm in bysrc}; rr = []; i = 0
        while any(i < len(v) for v in per.values()):
            for nm, v in per.items():
                if i < len(v): rr.append((nm, v[i]))
            i += 1
        final = []
        for nm, c in rr:
            rep = c['m'][0]
            if any(wdist(rep, o[1]['m'][0]) < max(4, .33 * rep['n']) for o in final if o[1]['m'][0]['N'] == rep['N']): continue
            final.append((nm, c))
        final = final[:want]
        for i, (nm, c) in enumerate(sorted(final, key=lambda x: (x[1]['m'][0]['n']))): TPL.append(make_template(c, nm, kind, '%s%02d' % (pref, i + 1)))
    json.dump(dict(version=1, note='Шаблоны флоу из готовых песен: только позиции слотов (окно 2 такта, сетка 16 или 12 на такт), смещения мс от слота, длины в слотах, паузы и привязка слога к кик/снейр/хэт. Текстов нет.',
                   sources=META, stats=STATS, templates=TPL), open(out, 'w'), indent=1, ensure_ascii=False)
    print('templates', len(TPL), {k: sum(1 for t in TPL if t['kind'] == k) for k in ('verse', 'hook')}, [(t['id'], t['n'], t['grid'], t['src'][:3], t['support']) for t in TPL])


if __name__ == '__main__': main()
