#!/usr/bin/env python3
"""Рэп-прототип: слова (Piper kristin, банк слов) -> слоги на сетку 1/16 по событиям движка -> WORLD-подгонка -> шина -> микс.
python3 rapvox.py <имя-стиля> [сид текста]   (вход /tmp/rap/<имя>.json + _music.wav от export_beat.py; выход OUT/rap_<имя>.mp3, dry_<имя>.mp3, <имя>_rap.json)"""
import sys, os, json, time, pickle, random, subprocess, numpy as np, soundfile as sf
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..'))
import nv, fit, lex, lyrics
from scipy.signal import butter, sosfilt, lfilter, fftconvolve, resample_poly
SR = 44100; BANK = os.environ.get('RAP_BANK', '/tmp/rap/bank'); os.makedirs(BANK, exist_ok=True)
STYLES = {
 'phonk': dict(flows={'stopstart': .35, 'straight': .3, 'triplet': .35}, n=(9, 12), pocket=.014, shift=-3.0, damp=.35, hs=.5, dist=(.30, 'tanh'), crush=.22, rev=(.5, .10), dly=.30, dbl=True, themes=['dark', 'night', 'ghost'], adl=['yeah', 'uh', 'skrrt', 'ayy'], ad_p=.55),
 'rage': dict(flows={'straight': .55, 'double': .45}, n=(10, 13), pocket=.0, shift=-1.0, damp=.5, hs=.4, dist=(.38, 'hard'), crush=.0, rev=(.4, .07), dly=.22, dbl=True, themes=['rage', 'fire'], adl=['what', 'yeah', 'skrrt', 'ayy', 'brr'], ad_p=.7),
 'drill': dict(flows={'drill': .8, 'straight': .2}, n=(9, 12), pocket=.008, shift=-4.0, damp=.25, hs=.3, dist=(.06, 'tanh'), crush=.0, rev=(.25, .03), dly=.12, dbl=False, themes=['city', 'dark', 'money'], adl=['yeah', 'uh', 'huh'], ad_p=.4),
 'cloud': dict(flows={'triplet': .5, 'straight': .3, 'stopstart': .2}, n=(7, 10), pocket=.022, shift=0.5, damp=.6, hs=.75, dist=(.05, 'tanh'), crush=.0, rev=(1.8, .35), dly=.45, dbl=True, themes=['love', 'night', 'rain'], adl=['yeah', 'okay', 'woo', 'ayy'], ad_p=.5),
}
FP = nv.FP / 1000
# ---------- банк слов ----------
class _W(dict):
    def __missing__(self, w): n, s_, p = lex.syl_info(w); self[w] = dict(n=n, s=s_, ipa=p); return self[w]
W = _W(json.load(open(os.path.join(HERE, 'words.json'))))
_B = {}
def crop_island(x, sr, db=14, bridge=.12, tail=.07):
    """Piper на одиночных словах иногда тянет «хвост» (drift = 2 с): берём первый остров энергии (порог пик-14 дБ, мосты ≤120 мс) + затухание"""
    h = int(.01 * sr); n = len(x) // h; e = 20 * np.log10(np.sqrt((x[:n * h].reshape(n, h) ** 2).mean(1)) + 1e-7); on = e > e.max() - db
    i = int(np.argmax(on)); j = i; gap = int(bridge / .01)
    while j + 1 < n and on[j + 1:j + 1 + gap].any(): j = j + 1 + int(np.argmax(on[j + 1:j + 1 + gap]))
    return x[max(0, i - 3) * h:min(len(x), (j + 1) * h + int(tail * sr))]
def bank(word, take=0):
    """слово (изолированно) -> {A: WORLD-анализ, sy: [(a,b)], n, s}. Диск-кэш: BANK/<слово>_<take>.pkl. take: другое случайное зерно VITS (дубли)."""
    key = (word, take)
    if key in _B: return _B[key]
    p = f'{BANK}/{word.replace(chr(39), "_")}_{take}.pkl'
    if os.path.exists(p): _B[key] = pickle.load(open(p, 'rb')); return _B[key]
    t = time.time(); txt = lex.TTSALIAS.get(word, word); x, sr, dt = nv.tts('en', txt, ns=.667 + .1 * take); x = crop_island(x, sr); A = nv.trim(nv.analyze(x, sr)); A['sr'] = sr
    k = W[word]['n']; r = dict(A=A, sy=nv.split_syl(A, k), n=k, s=W[word]['s'], dur=len(x) / sr, tts=dt, tot=time.time() - t, word=word); pickle.dump(r, open(p, 'wb')); _B[key] = r; return r
_L = {}
def line_bank(words, take=0):
    """строка целиком одним вызовом Piper (контекст/коартикуляция сохраняются) -> WORLD -> k слогов по долинам энергии. Кэш по тексту+take."""
    text = ' '.join(words); key = (text, take)
    if key in _L: return _L[key]
    p = f'{BANK}/L_{int(__import__('hashlib').md5(text.encode()).hexdigest()[:8], 16)}_{take}.pkl'
    if os.path.exists(p): _L[key] = pickle.load(open(p, 'rb')); return _L[key]
    t = time.time(); x, sr, dt = nv.tts('en', text, ns=.667 + .08 * take); x = crop_island(x, sr, db=22, bridge=.5); A = nv.trim(nv.analyze(x, sr)); A['sr'] = sr
    k = sum(W[w]['n'] for w in words); r = dict(A=A, sy=nv.split_syl(A, k), k=k, dur=len(x) / sr, tts=dt, tot=time.time() - t, text=text); pickle.dump(r, open(p, 'wb')); _L[key] = r; return r
def sylls_of(words, take=0):
    b = line_bank(words, take); out = []; seq = []
    for wi, w in enumerate(words):
        func = w in lex.FUNC or w in ('i', 'we', 'they', 'and')
        for i in range(W[w]['n']): seq.append(dict(word=w, wi=wi, i=i, k=W[w]['n'], stress=(not func) and (i == W[w]['s']), func=func, last=(wi == len(words) - 1 and i == W[w]['n'] - 1)))
    for q, (a, bb) in zip(seq, b['sy']):
        f = b['A']['f0'][a:bb]; f = f[f > 0]; q.update(A=b['A'], a=a, b=bb, nm=(69 + 12 * np.log2(np.median(f) / 440)) if len(f) else None); out.append(q)
    return out
# ---------- сетка и поток ----------
def metric_w(s): return 1.0 if s % 4 == 0 else .5 if s % 2 == 0 else .15
def bar_weights(ev, b0, sd):
    """вес шагов 0..15 такта: метрика + удары кика/снейра движка (по ближайшему шагу)"""
    w = np.array([metric_w(s) for s in range(16)]) * .5
    for name, g in (('kick', 1.0), ('snare', 1.3)):
        for x in ev[name]:
            s = (x[0] - b0) / sd
            if -.6 <= s < 15.6: w[int(round(s)) % 16] += .9 * g * min(1, x[1] + .2)
    return w
def slots(flow, n, rng):
    """→ n позиций (шаги, float) в такте 0..16 по типу потока"""
    if flow == 'triplet': grid = [k * 4 / 3 for k in range(12)]; wt = [1.0 if k % 3 == 0 else .55 for k in range(12)]
    elif flow == 'double': grid = list(range(16)); wt = [1.0 if k % 2 == 0 else .75 for k in range(16)]
    elif flow == 'drill':
        acc = [0, 3, 6, 8, 11, 14]; grid = list(range(16)); wt = [3.0 if k in acc else (1.2 if (k - 1) in acc else .25) for k in range(16)]
    elif flow == 'stopstart':
        pos = []; s = rng.choice([0, 0, 2]); 
        while len(pos) < n and s < 16:
            r = rng.choice([3, 4, 5, 4]); pos += [s + j for j in range(r) if s + j < 16]; s += r + rng.choice([2, 2, 3]);
        pos = pos[:n]
        if len(pos) < n: pos = sorted(set(pos) | set(rng.sample([k for k in range(16) if k not in pos], n - len(pos))))
        return [float(p) for p in sorted(pos)]
    elif flow == 'hook': grid = list(range(0, 16, 2)); wt = [1.0 if k % 4 == 0 else .7 for k in range(0, 16, 2)]
    else: grid = list(range(16)); wt = [metric_w(k) + .3 for k in range(16)]
    n = min(n, len(grid)); idx = set(); w = list(wt)
    while len(idx) < n:
        k = rng.choices(range(len(grid)), w)[0]; idx.add(k); w[k] = 0
    return [grid[k] for k in sorted(idx)]
def place(sy, flow, bw, rng, tries=200, land=11.0):
    """подбор позиций слогов строки: ударные слоги на сильные шаги (кик/снейр), последний слог не раньше `land`. → список шагов"""
    n = len(sy); best = None
    for _ in range(tries):
        p = slots(flow, n, rng)
        if p[-1] < land: continue
        c = -sum((1.0 if s['stress'] else .12) * bw[int(round(q)) % 16] for s, q in zip(sy, p)) - .6 * (1 if p[0] <= 2 else 0)
        if best is None or c < best[0]: best = (c, p)
    return best[1] if best else slots(flow, n, rng)
# ---------- рендер ----------
import numpy as np
def render_rap(sylls, sr, tail=.4, vib=False, nat=.12, seed=0):
    import numpy as np; nv_ = nv; FP = nv.FP; pw = nv.pw; nucleus = nv.nucleus; midi_hz = nv.midi_hz
    """sylls: [{A, a, b, t0 (начало гласной, с), D (длина ноты, с), m (MIDI), m_prev}] → моно float32 (сухой голос).
    Согласный онсет предшествует t0, гласная растягивается до D - кода, высота = нота (+ ≤12 % естественной микро-интонации, вибрато 5 цент у длинных)."""
    fp = FP / 1000; T = int((max(s['t0'] + s['D'] for s in sylls) + tail) / fp) + 4; sp0 = None
    F0 = np.zeros(T); SP = None; AP = np.ones((T, sylls[0]['A']['ap'].shape[1])); cur = 0; rng = np.random.RandomState(seed)
    for s in sylls:
        A = s['A']; a, b = s['a'], s['b']; na, nb = nucleus(A, a, b); sp, ap, f0 = A['sp'], A['ap'], A['f0']
        if SP is None: SP = np.full((T, sp.shape[1]), 1e-9)
        on = list(range(a, na)); co = list(range(nb, b)); nuc = list(range(na, nb)); cs = s.get('cs', 1.0)
        if cs < 1:
            pick = lambda l: [l[int(round(i))] for i in np.linspace(0, len(l) - 1, max(1, int(round(len(l) * cs))))] if len(l) > 1 else l
            on, co = pick(on), pick(co)
        D = s['D']; t0f = int(round(s['t0'] / fp)); coN = len(co); nucT = max(int(D / fp) - coN, 6)
        # онсет: не раньше курсора
        st = t0f - len(on)
        if st < cur: drop = cur - st; on = on[drop:]; st = cur
        # индексы источника для гласной: 1:1 на краях (8 кадров), середина растягивается
        edge = min(8, len(nuc) // 3)
        if nucT <= len(nuc) or len(nuc) < 4: pos = np.linspace(0, len(nuc) - 1, nucT)
        else:
            mid = np.linspace(edge, len(nuc) - 1 - edge, nucT - 2 * edge); pos = np.concatenate([np.arange(edge), mid, np.arange(len(nuc) - edge, len(nuc))]) if edge else mid
        seq = [(i, False) for i in on] + [(na + p, True) for p in pos] + [(i, False) for i in co]
        mprev = s.get('m_prev', s['m']); m = s['m']
        for k, (src, isn) in enumerate(seq):
            o = st + k
            if o >= T: break
            lo = int(np.floor(src)); hi = min(lo + 1, A['n'] - 1); w = src - lo
            SP[o] = np.exp((1 - w) * np.log(sp[lo] + 1e-12) + w * np.log(sp[hi] + 1e-12)); AP[o] = (1 - w) * ap[lo] + w * ap[hi]
            voiced = f0[lo] > 0 and f0[hi] > 0
            if voiced:
                tt = (o - t0f) * fp; g = np.clip((tt + .03) / s.get('gl', .06), 0, 1); mm = mprev + (m - mprev) * (3 * g * g - 2 * g ** 3)   # глайд ≤90 мс от прошлой ноты
                dev = 12 * np.log2(max(f0[lo], 1) / max(np.median(f0[a:b][f0[a:b] > 0]), 1)) if (f0[a:b] > 0).any() else 0
                v = 0.05 * np.sin(2 * np.pi * 5.2 * tt) * min(1, max(0, (tt - .25) / .3)) if (vib and D >= .5) else 0
                F0[o] = midi_hz(mm + nat * dev + v)
        cur = st + len(seq)
    sil = SP[:, 0] <= 1e-9
    if SP is None: return np.zeros(int(tail * sr), np.float32)
    SP[sil] = SP[~sil].min() if (~sil).any() else 1e-9
    y = pw.synthesize(F0, SP, AP, sr, FP).astype(np.float32); return y

def render_syl(items, sr, nat, seed):
    """items: [{A,a,b,t0 (начало гласной), D, m, m_prev}] -> моно сухой; вибрато нет"""
    return render_rap(items, sr, tail=.5, vib=False, nat=nat, seed=seed)
def hz_med(A): f = A['f0'][A['f0'] > 0]; return float(np.median(f)) if len(f) else 200.
def scale_from(ev, t0, t1):
    """лад из лида: pc гистограмма (вес = длительность) -> 7 самых весомых pc; тоника = самый весомый"""
    h = np.zeros(12)
    for x in ev['lead']:
        if t0 <= x[0] < t1: h[int(x[2]) % 12] += x[1]
    if h.sum() == 0:
        for x in ev['lead']: h[int(x[2]) % 12] += x[1]
    pcs = sorted(np.argsort(-h)[:7].tolist()); return pcs, int(np.argmax(h))
def hook_motif(pcs, tonic, center, nwords, rng):
    """контур по словам в ладу, в окне center-3..center+7, финал — тоника/квинта"""
    cand = [m for m in range(int(center) - 2, int(center) + 10) if m % 12 in pcs]; cand.sort()
    ton = [m for m in cand if m % 12 == tonic] or cand; i = cand.index(min(ton, key=lambda m: abs(m - center))); out = [cand[i]]
    for _ in range(nwords - 1):
        i = int(np.clip(i + rng.choice([-2, -1, -1, 1, 1, 2, 3]), 0, len(cand) - 1)); out.append(cand[i])
    out[-1] = min(ton, key=lambda m: abs(m - out[0] - rng.choice([0, -2, 3]))); return out
def pan_stereo(x, p):
    th = (p + 1) * np.pi / 4; return np.stack([x * np.cos(th), x * np.sin(th)], 1)
def build(name, seed=1, out='/home/claude/out_rap', win=30., mode='word', mild=False, log=print):
    st = STYLES[name]; ev = json.load(open(f'/tmp/rap/{name}.json')); mus, msr = sf.read(f'/tmp/rap/{name}_music.wav'); assert msr == SR
    rng = random.Random(seed); bl = 240 / ev['bpm']; sd = bl / 16; T = {}; t_all = time.time(); themes = st['themes']
    secs = ev['sections']; vs = next(s for s in secs if s['name'] == 'verse'); hk = next(s for s in secs if s['name'] == 'hook' and s['t0'] > vs['t0'])
    wend = min(hk['t1'], vs['t0'] + win); pcs, tonic = scale_from(ev, hk['t0'], hk['t1'])
    # --- текст ---
    used = set(); V = lyrics.gen_verse(themes, 6, st['n'], rng.choice(['AABB', 'ABAB']), rng, used, mild)
    H = lyrics.gen_hook(themes, rng, mild, target=(6, 9)); T['lyrics'] = time.time() - t_all
    # расписание: (такт-старт t, строка, роль)
    nb_v = int(round((vs['t1'] - vs['t0']) / bl)); nb_h = int(round((hk['t1'] - hk['t0']) / bl)); sched = []
    vpat = [0, 1, 2, 3, None, 4, 5, None][:nb_v] + [None] * max(0, nb_v - 8)
    for b, li in enumerate(vpat):
        if li is not None: sched.append(dict(t=vs['t0'] + b * bl, line=V[li], role='verse', bar=b, lastrap=(li == 5)))
    for b in range(nb_h):
        if hk['t0'] + b * bl < wend - .5: sched.append(dict(t=hk['t0'] + b * bl, line=H[b % 4], role='hook', bar=b, lastrap=(b == nb_h - 1)))
    # --- слоги, позиции, ноты ---
    t1 = time.time(); ul = sorted({' '.join(s['line']['w']) for s in sched}); [line_bank(u.split(), 0) for u in ul]; [bank(w) for w in st['adl']]; T['tts_lines_s'] = sum(line_bank(u.split(), 0)['tot'] for u in ul); T['tts_lines_audio_s'] = sum(line_bank(u.split(), 0)['dur'] for u in ul); T['n_lines_unique'] = len(ul)
    A0 = [hz_med(line_bank(u.split(), 0)['A']) for u in ul]; nat_med = 69 + 12 * np.log2(np.median(A0) / 440); center = nat_med + st['shift']
    hook_notes = {}; syl_log = []; chains = {'lead': [], 'adl': [], 'd1': [], 'd2': []}; ends = []; flow_log = []
    for si, s in enumerate(sched):
        words = s['line']['w']; sy = sylls_of(words); hookline = s['role'] == 'hook'
        flow = 'hook' if hookline else rng.choices(list(st['flows']), list(st['flows'].values()))[0]
        if hookline and s['line']['text'] in hook_notes: pos = hook_notes[s['line']['text']]['pos']
        else: bw = bar_weights(ev, s['t'], sd); pos = place(sy, flow, bw, rng, land=11 if not hookline else 10)
        if hookline and s['line']['text'] not in hook_notes: hook_notes[s['line']['text']] = dict(pos=pos, mot=hook_motif(pcs, tonic, center, len(words), rng))
        mot = hook_notes[s['line']['text']]['mot'] if hookline else None; s['pos'] = pos; s['flow'] = flow; s['sy'] = sy; s['mot'] = mot; flow_log.append(flow)
    # главный рендер + 2 дубля хука (другие дубли VITS) + эд-либы
    def render_all(take, jit, dbl):
        items = []; meta = []
        for s in sched:
            if dbl and s['role'] != 'hook': continue
            sy = s['sy'] if take == 0 else sylls_of(s['line']['w'], take); pos = s['pos']; n = len(sy); starts = []
            for i, (q, y) in enumerate(zip(pos, sy)):
                ons = min(.14, (y['b'] and (nv.nucleus(y['A'], y['a'], y['b'])[0] - y['a'])) * FP); starts.append((s['t'] + q * sd + st['pocket'] + rng.uniform(-jit, jit), ons))
            hold = .6 if s['role'] == 'hook' else .38
            for i, y in enumerate(sy):
                t_slot, ons = starts[i]; t0 = t_slot + .5 * ons
                nxt = (starts[i + 1][0] + 0.0 - .5 * starts[i + 1][1] * 0 - starts[i + 1][1] * .5 + 0) if i + 1 < n else t0 + hold
                nxt = starts[i + 1][0] - .5 * starts[i + 1][1] if i + 1 < n else t0 + hold
                D = max(.035, min(nxt - t0 - .004, hold)); mm = (s['mot'][y['wi']] + (1 - st['hs']) * .6 * ((y['nm'] - nat_med) if y['nm'] is not None else 0)) if s['mot'] else center
                if s['mot'] is None: mm = center + st['damp'] * ((y['nm'] - nat_med) if y['nm'] is not None else 0) * 1.0 + (.8 if y['stress'] else 0) - (1.0 if y['last'] else 0) + rng.uniform(-.2, .2)
                na_, nb_ = nv.nucleus(y['A'], y['a'], y['b']); cl = ((na_ - y['a']) + (y['b'] - nb_)) * FP; avail = (starts[i + 1][0] - starts[i][0]) if i + 1 < n else hold
                cs = float(np.clip((avail - .05) / max(cl, 1e-3), .5, 1.0))
                it = dict(A=y['A'], a=y['a'], b=y['b'], t0=t0, D=D, m=mm, m_prev=mm, cs=cs); items.append(it)
                meta.append(dict(cs=cs, ons=starts[i][1], word=y['word'], si=si_of(s), t_slot=t_slot, t0=t0, D=D, stress=bool(y['stress']), func=bool(y['func']), last=bool(y['last']), role=s['role'], bar=s['bar'], step=pos[i], m=mm))
        for j in range(1, len(items)): items[j]['m_prev'] = items[j - 1]['m'] if items[j]['t0'] - (items[j - 1]['t0'] + items[j - 1]['D']) < .15 else items[j]['m']
        nat = (st['damp'] * .5 + .1) if not dbl else .2; y = render_syl(items, 22050, nat, take) if False else render_syl(items, items[0]['A']['sr'], nat, take); return y, items[0]['A']['sr'], meta
    def si_of(s): return sched.index(s)
    t1 = time.time(); y0, sr0, meta = render_all(0, .004, False); T['render_s'] = time.time() - t1
    # поправка громкости слогов: функциональные -3 дБ, ударные +1.5
    def apply_gain(y, sr, meta):
        g = np.ones(len(y)); 
        for m in meta:
            a, b = int(m['t0'] * sr), int((m['t0'] + m['D']) * sr); g[max(0, a - int(.03 * sr)):b + int(.03 * sr)] = 10 ** ((-3 if m['func'] else (1.5 if m['stress'] else 0)) / 20)
        from scipy.ndimage import uniform_filter1d
        return y * uniform_filter1d(g, int(.02 * sr))
    y0 = apply_gain(y0, sr0, meta); off = vs['t0']; a0 = int(off * SR); a1 = int(wend * SR); NW = a1 - a0
    crop = lambda x: np.pad(x[a0:a1], [(0, max(0, NW - len(x[a0:a1])))] + [(0, 0)] * (x.ndim - 1))
    mus = crop(mus); lead = crop(fit.to44(y0, sr0))
    t1 = time.time()
    if st['dbl']:
        d1, _, m1 = render_all(1, .009, True); d2, _, m2 = render_all(2, .011, True); d1 = crop(fit.to44(d1, sr0)); d2 = crop(fit.to44(d2, sr0))
    else: d1 = d2 = np.zeros(1)
    T['dbl_s'] = time.time() - t1
    # эд-либы: хвост строки после последнего слога + паузы
    t1 = time.time(); adl = []; adl_log = []
    for s in sched:
        if s['role'] == 'verse' and rng.random() > st['ad_p']: continue
        last_step = s['pos'][-1]; step = 14.0 if last_step < 13 else 15.0
        if s['role'] == 'hook' and s['bar'] % 2 == 0: continue
        w = rng.choice(st['adl']); b = bank(w); sy = [dict(A=b['A'], a=a, b=bb) for a, bb in b['sy']]
        t0 = s['t'] + step * sd + st['pocket']; it = [dict(sy[0], t0=t0, D=.22 if w != 'skrrt' else .3, m=center - 1.5, m_prev=center - 1.5)]; adl.append((it, w, t0, len(adl) % 2))
    # пустые такты куплета: эд-либ в начале (ответ)
    for s0 in range(len(vpat)):
        if vpat[s0] is None and rng.random() < .8 + 0 and st['ad_p'] > .3:
            w = rng.choice(st['adl']); b = bank(w); t0 = vs['t0'] + s0 * bl + (2 if rng.random() < .5 else 6) * sd * 2 + st['pocket']
            adl.append(([dict(A=b['A'], a=b['sy'][0][0], b=b['sy'][0][1], t0=t0, D=.25, m=center - 2, m_prev=center - 2)], w, t0, len(adl) % 2))
    advox = np.zeros((len(mus), 2)); n0 = len(mus) 
    for it, w, t0, side in adl:
        y = fit.to44(render_syl([dict(it[0], t0=.1)], it[0]['A']['sr'], .3, 3), it[0]['A']['sr']); a = int((t0 - off - .1) * SR); y = y[:int(.7 * SR)]
        stz = pan_stereo(y * 10 ** (-5.5 / 20), .55 if side else -.55); e = min(len(advox), a + len(stz))
        if a >= 0 and e > a: advox[a:e] += stz[:e - a]
        adl_log.append(dict(word=w, t=t0, side=side))
    T['adlib_s'] = time.time() - t1
    # --- голосовая шина ---
    t1 = time.time(); n = len(mus); lead = np.pad(lead, (0, max(0, n - len(lead))))[:n]
    for m in meta: m['t0'] -= off; m['t_slot'] -= off
    
    kicks = [[x[0] - off, x[1]] for x in ev['kick'] if 0 <= x[0] - off < n / SR]; sdl = 60 / ev['bpm']
    # заполнения: статтер на последнем слоге последней строки куплета, tape stop на конце хука
    lm = [m for m in meta if m['last']]; fills = []
    vlast = [m for m in lm if m['role'] == 'verse']; hlast = [m for m in lm if m['role'] == 'hook']
    def stutter(y, t, slice_s=.075, reps=4):
        a = int(t * SR); seg = y[a:a + int(slice_s * SR)].copy(); seg *= np.hanning(len(seg)) ** .3
        if len(seg) < 100: return y
        y = y.copy(); y[a:a + int(.3 * SR)] *= 0; 
        for r in range(reps): 
            b = a + r * int(slice_s * 1.3 * SR); e = min(len(y), b + len(seg)); y[b:e] += seg[:e - b] * (1 - .18 * r)
        return y
    def tape_stop(y, t, dur=.4):
        a = int(t * SR); L = int(dur * SR); seg = y[a:a + L + int(.5 * SR)]; sp = np.clip(1 - np.linspace(0, 1, L) ** 1.6, 0, 1); pos = np.cumsum(sp); pos = pos[pos < len(seg) - 2]
        w = np.interp(pos, np.arange(len(seg)), seg) * np.linspace(1, .0, len(pos)) ** .5; y = y.copy(); y[a:a + L + int(.5 * SR)] = 0; e = min(len(y), a + len(w)); y[a:e] = w[:e - a]; return y
    if vlast: lead = stutter(lead, vlast[-1]['t0'] + .02); fills.append(('stutter', vlast[-1]['t0']))
    hl = [m for m in meta if m['role'] == 'hook']
    if hlast and (hlast[-1]['t0'] + .4 < n / SR): lead = tape_stop(lead, hlast[-1]['t0'] + .12); fills.append(('tape_stop', hlast[-1]['t0']))
    def bus(x, dist, crush, hp=120):
        x = sosfilt(butter(4, hp, 'hp', fs=SR, output='sos'), x); x = fit.biquad_peak(x, SR, 300, -2.0, .8)
        # де-эссер: полоса 5-9 кГц, блочное снижение
        bp = sosfilt(butter(2, [5000, 9000], 'bp', fs=SR, output='sos'), x); hop = int(.002 * SR); nb = len(x) // hop; env = np.sqrt((bp[:nb * hop] ** 2).reshape(nb, hop).mean(1)) + 1e-9
        thr = np.percentile(env[env > 1e-6], 85) if (env > 1e-6).any() else 1; gr = np.clip(thr / env, .35, 1); gr = np.minimum.accumulate(gr[::-1])[::-1] * 0 + gr
        from scipy.ndimage import uniform_filter1d
        g = np.repeat(uniform_filter1d(gr, 3), hop); g = np.pad(g, (0, len(x) - len(g)), constant_values=1); x = x - bp * (1 - g) * 1.0
        # компрессор 3:1
        ev_ = np.sqrt((x[:nb * hop] ** 2).reshape(nb, hop).mean(1)) + 1e-9; db = 20 * np.log10(ev_); thr_db = np.percentile(db[db > -80], 55) if (db > -80).any() else -30
        gdb = np.where(db > thr_db, -(db - thr_db) * (1 - 1 / 3), 0); sm = np.zeros_like(gdb); c = 0
        for i, v in enumerate(gdb): c = v if v < c else c * .85 + v * .15; sm[i] = c   # атака мгновенная, релиз ~ .015 с/блок
        x = x * np.pad(np.repeat(10 ** (sm / 20), hop), (0, len(x) - nb * hop), constant_values=1); x = fit.biquad_peak(x, SR, 3000, 3.0, .9)
        pk = np.abs(x).max() + 1e-9; dry = x
        if dist > 0:
            d = np.tanh(x / pk * 4) if st['dist'][1] == 'tanh' else np.clip(x / pk * 5, -.6, .6) / .6; d = sosfilt(butter(2, 400, 'hp', fs=SR, output='sos'), d) * pk
            if crush > 0:
                q = 2 ** 9; d = np.repeat(np.round(d[::2] / pk * q) / q, 2)[:len(d)] * pk; d = np.pad(d, (0, len(x) - len(d)))
            x = (1 - dist * .6) * dry + dist * d * (np.abs(dry).max() / (np.abs(d).max() + 1e-9)) * .9
        return x
    dist, kind = st['dist']; vb = bus(lead, dist, st['crush'])
    # сайдчейн от кика (−1,5 дБ, 110 мс)
    sc = np.ones(n)
    for k in kicks:
        a = int(k[0] * SR); 
        if a >= n: continue
        L = int(.35 * SR); e = min(n, a + L); sc[a:e] *= 1 - .17 * min(1, k[1]) * np.exp(-np.arange(e - a) / (.11 * SR))
    vb = vb * sc
    # дубли: L/R, дальше от центра, -8 дБ, с той же шиной (лёгкой)
    dbl = np.zeros((n, 2))
    if st['dbl']:
        for d, p in ((d1, -.6), (d2, .6)):
            d = np.pad(d, (0, max(0, n - len(d))))[:n]; dbl += pan_stereo(bus(d, dist * .6, 0), p) * 10 ** (-8.5 / 20)
    # реверб + дилей-«выбросы» на последних словах строки
    rt, wet = st['rev']; rng2 = np.random.RandomState(3); nn = int(rt * SR); ir = rng2.randn(2, nn) * np.exp(-np.arange(nn) / (rt / 4.5 * SR)); ir[:, :int(.025 * SR)] = 0; ir /= np.abs(ir).sum(1, keepdims=True)
    rin = sosfilt(butter(2, [300, 7000], 'bp', fs=SR, output='sos'), vb); rev = np.stack([fftconvolve(rin, ir[c])[:n] for c in range(2)], 1) * wet * 1.2
    thr_in = np.zeros(n)
    for m in meta:
        if m['last'] and (m['role'] == 'hook' or rng.random() < .6):
            a = int((m['t0'] - .02) * SR); e = min(n, int((m['t0'] + m['D'] + .1) * SR)); thr_in[a:e] = vb[a:e]
    dt = int(sdl * .75 * SR); dl = np.zeros((n, 2)); cur = thr_in.copy(); lp = butter(2, 3800, 'lp', fs=SR, output='sos')
    for r in range(1, 6):
        cur = sosfilt(lp, np.roll(cur, dt)) * .5; dl[:, r % 2] += cur
    vstereo = np.stack([vb, vb], 1) * np.array([1, 1]) + rev + dl * st['dly'] * 1.0 + dbl + advox
    T['bus_s'] = time.time() - t1
    # --- микс ---
    t1 = time.time(); env = np.abs(vb); from scipy.signal import sosfiltfilt; env = sosfiltfilt(butter(2, 12, 'lp', fs=SR, output='sos'), env); env = np.clip(env / (env.max() * .25 + 1e-9), 0, 1)
    bp = butter(2, [1000, 4000], 'bp', fs=SR, output='sos'); mid = np.stack([sosfilt(bp, mus[:, c]) for c in range(2)], 1); m2 = mus - mid * (1 - 10 ** (-3.2 / 20)) * env[:, None]
    # уровень: RMS ведущего (по активным кадрам) = RMS музыки на хуке·10^(lv/20)
    h0, h1 = int((hk['t0'] - off) * SR), int((min(hk['t1'], wend) - off) * SR); act = np.abs(vb[h0:h1]) > np.abs(vb).max() * .05; rv = np.sqrt(np.mean(vb[h0:h1][act] ** 2)); rm = np.sqrt(np.mean(mus[h0:h1] ** 2)); lv = -1.5
    g = rm * 10 ** (lv / 20) / rv; mixd = m2 + vstereo * g
    T['mix_s'] = time.time() - t1; T['total_s'] = time.time() - t_all
    # мастер: тот же приём, что у движка не трогаем; здесь только потолок/нормализация до −9.5 LUFS через ffmpeg
    os.makedirs(out, exist_ok=True); tmp = f'/tmp/rap/_{name}.wav'; sf.write(tmp, np.clip(mixd, -1.5, 1.5), SR)
    r = subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', tmp, '-af', f'afade=t=out:st={len(mixd) / SR - .6:.2f}:d=0.6,loudnorm=I=-10:TP=-1.5:LRA=7', '-ar', str(SR), '-b:a', '192k', f'{out}/rap_{name}.mp3'])
    # сухой стем (только ведущий, без FX) — для метрик; mp3 8 с (2 примера)
    dry = lead; sf.write(f'/tmp/rap/{name}_dry.wav', dry, SR)
    d8 = lead[:int(8 * SR)]; sf.write(tmp, d8 / (np.abs(d8).max() + 1e-9) * .85, SR); subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', tmp, '-b:a', '160k', f'{out}/dry_{name}.mp3']); os.remove(tmp)
    info = dict(name=name, bpm=ev['bpm'], bar=bl, step=sd, t_vs=vs['t0'], t_hk=hk['t0'], wend=wend, center=center, nat_med=nat_med, scale=pcs, tonic=tonic, flows=flow_log, fills=fills, adlibs=adl_log, meta=meta, lines=[dict(t=s['t'], role=s['role'], text=s['line']['text'], n=s['line']['n'], flow=s['flow'], bar=s['bar']) for s in sched], times=T, style=st, seed=seed, win=(wend - vs['t0']))
    json.dump(info, open(f'{out}/{name}_rap.json', 'w'), default=float, ensure_ascii=False)
    print(name, 'lines', len(sched), 'syl', len(meta), 'win', round(wend - vs['t0'], 1), 's  build', {k: round(v, 2) for k, v in T.items()}); return info
if __name__ == '__main__':
    build(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 1)
