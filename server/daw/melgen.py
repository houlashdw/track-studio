"""Генератор своих мелодий «в духе» пака: обучается только на символических абстракциях (ноты в ступенях лада,
ритм по сетке 1/16, аккордовый набросок), аудио и сами мелодии не хранит и не воспроизводит.
Токены лежат ТОЛЬКО в томе Modal (/vol/state/mel_tokens.json, mel_model.json), не в репо.
Анти-копия: серия >= RUN_MAX подряд (интервал+ритм) или > OVL_MAX доли 4-грамм с одной обучающей петлёй → пересэмплировать."""
import os, json, random, math

NOTES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']
SCALE = {'minor': [0, 2, 3, 5, 7, 8, 10], 'major': [0, 2, 4, 5, 7, 9, 11]}
WIN = 32            # окно: 2 такта по 1/16
RUN_MAX = 6         # серия подряд из стольких токенов (интервал+ритм) — копия
OVL_MAX = 0.40      # доля 4-грамм
TRIES = 40
W_ORD = {3: .35, 2: .35, 1: .2, 0: .1}   # интерполяция порядков: высокий порядок не доминирует (меньше риск копии)
dens_of = lambda n: 's' if n <= 5 else 'm' if n <= 10 else 'd'


# ---------- 1) транскрипция (на Modal/CPU, нужен librosa) → токены ----------
def transcribe(path, bpm, key, mode):
    """аудио петли (8 тактов) → {'wins': [{'mode','dens','toks'}], 'chords': [8 корней в ступенях]} (только абстракции)"""
    import numpy as np, librosa
    R = 22050; y, _ = librosa.load(path, sr=R, mono=True, duration=8 * 4 * 60 / bpm + .5)
    st = 15 / bpm; hop = 512; ton = NOTES.index(key) if key in NOTES else 0
    f0, vf, _ = librosa.pyin(y, fmin=librosa.note_to_hz('C2'), fmax=librosa.note_to_hz('C6'), sr=R, frame_length=2048, hop_length=hop)
    oe = librosa.onset.onset_strength(y=y, sr=R, hop_length=hop); thr = np.percentile(oe, 80)
    tf = lambda t: int(t * R / hop); steps = 8 * 16; pcs = [None] * steps; ons = [False] * steps
    for s in range(steps):
        a, b = tf(s * st), max(tf((s + 1) * st), tf(s * st) + 1); seg = f0[a:b]; v = vf[a:b] if len(vf) else []
        ok = ~np.isnan(seg) if len(seg) else np.array([], bool)
        if len(seg) and ok.mean() >= .5:
            m = int(round(float(np.median(librosa.hz_to_midi(seg[ok]))))); pcs[s] = (m - ton) % 12
        ons[s] = bool(len(oe[a:b]) and oe[a:b].max() >= thr)
    wins = []
    for w in range(steps // WIN):
        seq = []; cur = None; n = 0   # (pc, старт)
        for s in range(w * WIN, (w + 1) * WIN):
            p = pcs[s]
            if p is None:
                if cur is not None: cur = None
                if seq and seq[-1][0] == 'R': continue
                seq.append(['R', s]); continue
            if cur is None or p != cur or ons[s] and (s - seq[-1][1]) >= 2: seq.append([p, s]); cur = p; n += 1
        tk = []
        for i, (p, s0) in enumerate(seq):
            e = seq[i + 1][1] if i + 1 < len(seq) else (w + 1) * WIN; tk.append('%s.%d' % (p, max(1, min(16, e - s0))))
        if n >= 3: wins.append(dict(mode=mode, dens=dens_of(n), toks=tk))
    # аккорды: корень на такт (хрома → ближайший диатонический трезвучие)
    ch = []
    try:
        C = librosa.feature.chroma_cqt(y=y, sr=R, hop_length=hop); sc = SCALE[mode]; bar = 4 * 60 / bpm
        for b in range(8):
            seg = C[:, tf(b * bar):max(tf((b + 1) * bar), tf(b * bar) + 1)].mean(1); best = (-1, 0)
            for r in sc:
                q = 3 if (r + 3) % 12 in sc and (r + 4) % 12 not in sc else 4
                sco = sum(seg[(ton + r + o) % 12] for o in (0, q, 7)); best = max(best, (sco, r))
            ch.append(best[1])
    except Exception: pass
    return dict(wins=wins, chords=ch)


# ---------- 2) модель: счётчики n-грамм по токенам (mode|dens) ----------
def train(loops):
    """loops: [{id, mode, wins, chords}] → модель {tables:{'mode|dens'|'mode|*': {ctx:{tok:n}}}, chords:{mode:[[...]]}}"""
    T = {}
    def add(tb, ctx, tok):
        d = T.setdefault(tb, {}).setdefault(ctx, {}); d[tok] = d.get(tok, 0) + 1
    for lp in loops:
        for w in lp['wins']:
            seq = ['^'] + w['toks'] + ['$']
            for i in range(1, len(seq)):
                for o in range(0, 4):
                    if i - o < 0: break
                    ctx = ','.join(seq[i - o:i]) if o else ''
                    for tb in (w['mode'] + '|' + w['dens'], w['mode'] + '|*'): add(tb, ctx, seq[i])
    ch = {}
    for lp in loops:
        if len(lp.get('chords', [])) == 8: ch.setdefault(lp['mode'], []).append(lp['chords'])
    return dict(tables=T, chords=ch)


def _probs(M, tb, hist):
    P = {}; tot_w = 0
    for o in (3, 2, 1, 0):
        if o > len(hist): continue
        d = M['tables'].get(tb, {}).get(','.join(hist[len(hist) - o:]) if o else '')
        if not d: continue
        s = sum(d.values()); w = W_ORD[o] * (1 if s >= 2 or o == 0 else .4); tot_w += w
        for k, v in d.items(): P[k] = P.get(k, 0) + w * v / s
    return {k: v / tot_w for k, v in P.items()} if tot_w else {}


def _pick(R, P, temp=1.1):
    ks = list(P); ws = [p ** (1 / temp) for p in P.values()]; return R.choices(ks, ws)[0]


def _window(R, M, mode, dens):
    tb = mode + '|' + dens
    if tb not in M['tables']: tb = mode + '|*'
    for _ in range(30):
        hist = ['^']; out = []; t = 0
        while t < WIN and len(out) < 40:
            P = _probs(M, tb, hist[-3:])
            if not P: break
            tok = _pick(R, P)
            if tok == '$':
                if len(out) >= 3: break
                continue
            if tok == '^': continue
            p, d = tok.split('.'); d = int(d); d = min(d, WIN - t); out.append((p, d)); hist.append(tok); t += d
        if len(out) >= 3 and sum(1 for p, _ in out if p != 'R') >= 3:
            if t < WIN:
                if out[-1][0] != 'R': out.append(('R', WIN - t))
                else: out[-1] = ('R', out[-1][1] + WIN - t)
            return out
    return None


# ---------- 3) нотная последовательность и guard ----------
def _gtoks(seq):
    """seq: [(pc|'R', ioi)] → токены сравнения (интервал от предыдущей ноты, ритм); транспонирование не скрывает копию"""
    out = []; prev = None
    for p, d in seq:
        if p == 'R': out.append('R.%d' % d); continue
        p = int(p)
        if prev is None: out.append('0.%d' % d)
        else: iv = (p - prev + 6) % 12 - 6; out.append('%d.%d' % (iv, d))
        prev = p
    return out


def _grams(t, n): return {tuple(t[i:i + n]) for i in range(len(t) - n + 1)}


class Guard:
    def __init__(self, loops):
        self.i4 = {}; self.i6 = {}; self.n = len(loops)
        for k, lp in enumerate(loops):
            g = []
            for w in lp['wins']: g += _gtoks([(t.split('.')[0] if t.startswith('R') else int(t.split('.')[0]), int(t.split('.')[1])) for t in w['toks']]) + ['|']
            for x in _grams(g, 4):
                if '|' not in x: self.i4.setdefault(x, set()).add(k)
            for x in _grams(g, RUN_MAX):
                if '|' not in x: self.i6.setdefault(x, set()).add(k)

    def check(self, seq):
        """→ (ok, max_overlap, run_hit)"""
        g = _gtoks(seq); g4 = _grams(g, 4); cnt = {}; run = False
        for x in g4:
            for k in self.i4.get(x, ()): cnt[k] = cnt.get(k, 0) + 1
        mo = max(cnt.values()) / max(1, len(g4)) if cnt else 0.0
        for x in _grams(g, RUN_MAX):
            if x in self.i6: run = True; break
        return (not run and mo <= OVL_MAX), round(mo, 3), run


# ---------- 4) генерация фразы ----------
def _snap_scale(pc, sc):
    return min(sc, key=lambda s: min((pc - s) % 12, (s - pc) % 12))


def _answer(R, seq, mode):
    """ответ на фразу: те же ритмы, сдвиг на ступени лада (±1/±2); часть токенов оставляем — «перекличка», не копия"""
    sc = SCALE[mode]; k = R.choice([1, -1, 2, -2]); out = []
    for p, d in seq:
        if p == 'R': out.append((p, d)); continue
        i = sc.index(_snap_scale(int(p), sc)); out.append((str((sc[(i + k) % 7]) % 12), d))
    return out


def gen_notes(M, G, seed, mode='minor', dens='m', tries=TRIES):
    """→ (notes[(pc|R, ioi)] на 8 тактов (128 шагов), chords[4 корня], log) или (None, None, log)"""
    best = None; sc = SCALE[mode]
    for t in range(1, tries + 1):
        R = random.Random(seed * 1000 + t)
        w1 = _window(R, M, mode, dens); w2 = _window(R, M, mode, dens)
        if not w1 or not w2: continue
        if w2[-1][0] != 'R':   # конец фразы тяготеет к тонике/квинте
            if R.random() < .7: w2[-1] = (str(R.choice([0, 0, 7, 3 if mode == 'minor' else 4])), w2[-1][1])
        P = w1 + w2; V = list(_answer(R, w1, mode)) + (_answer(R, w2, mode) if R.random() < .5 else (_window(R, M, mode, dens) or w2))
        seq = P + V; ok, mo, run = G.check(seq)
        if best is None or mo < best[0]: best = (mo, seq, t)
        if ok:
            return seq, _chords(R, M, mode), dict(tries=t, max_overlap=mo, run_hit=False, ok=True)
    return None, None, dict(tries=tries, max_overlap=(best[0] if best else None), ok=False)


def _chords(R, M, mode):
    sc = SCALE[mode]; L = [c for c in M.get('chords', {}).get(mode, []) if all(r in sc for r in c)]
    if L: c = R.choice(L); return list(c[:4])
    return R.choice([[0, 8, 3, 10], [0, 5, 8, 7], [0, 10, 8, 7], [0, 3, 8, 10]]) if mode == 'minor' else [0, 7, 9, 5]


# ---------- 5) рендер (синтез как synth_mel: лид + арп + пэд) ----------
def render(path, bpm, key, seq, chords, seed, mode='minor'):
    import numpy as np, soundfile as sf
    R = random.Random(seed); SRt = 44100; beat = 60 / bpm; S16 = beat / 4; n = int(32 * beat * SRt); out = np.zeros(n, dtype=np.float32)
    idx = NOTES.index(key); root = 45 + idx % 12 if idx < 7 else 33 + idx; sc = SCALE[mode]; hz = lambda m: 440 * 2 ** ((m - 69) / 12)
    def tone(f, d, amp, pl=True):
        m = int(d * SRt); t = np.arange(m) / SRt; w = np.sin(2 * np.pi * f * t) + .5 * np.sin(4 * np.pi * f * t) * np.exp(-t * 6) + .25 * np.sign(np.sin(2 * np.pi * f * 1.003 * t)) * np.exp(-t * 9)
        e = np.exp(-t * (7 if pl else 1.2)) * np.minimum(1, t * 400) * (np.minimum(1, (d - t) * 60) if not pl else 1); return (amp * w * e).astype(np.float32)
    def add(t0, x):
        m_ = min(len(x), n - t0)
        if m_ > 0: out[t0:t0 + m_] += x[:m_]
    ct = lambda r: [r % 12, (r + (3 if (r + 3) % 12 in sc and (r + 4) % 12 not in sc else 4)) % 12, (r + 7) % 12]
    # лид: высота по ближайшей октаве от предыдущей ноты, диапазон root+17..root+36
    lo, hi = root + 17, root + 36; prev = None; s = 0; notes = []
    for p, d in seq:
        if p != 'R':
            pc = int(p); bar = (s // 16) % 4; cr = ct(chords[bar])
            if s % 4 == 0 and pc not in cr and R.random() < .5: pc = min(cr, key=lambda c: min((pc - c) % 12, (c - pc) % 12))
            if prev is None: m = lo + (root + pc - lo) % 12 + 12
            else: m = prev + ((root + pc - prev + 6) % 12 - 6)
            while m > hi: m -= 12
            while m < lo: m += 12
            prev = m; notes.append((s, m, d))
        s += d
    for s, m, d in notes: add(int(s * S16 * SRt), tone(hz(m), min(d * S16 * 1.1, 3 * beat), .2))
    for bar in range(8):
        r = root + chords[(bar // 1) % 4 if bar < 4 else bar - 4]; ch = [r, r + (3 if (r - root + 3) % 12 in sc and (r - root + 4) % 12 not in sc else 4), r + 7, r + 12]
        for q in range(8): add(int((bar * 4 + q / 2) * beat * SRt), tone(hz(ch[[0, 1, 2, 1, 0, 2, 3, 2][q] % 4] + 12), .5 * beat, .1))
        if bar % 2 == 0:
            for c in ch[:3]: add(int(bar * 4 * beat * SRt), tone(hz(c + 12), 7.5 * beat, .06, pl=False))
    out = np.tanh(1.4 * out) * .7; sf.write(path, np.stack([out, out], 1), SRt, subtype='PCM_16'); return path


# ---------- удобные обёртки ----------
def load(state_dir):
    M = json.load(open(os.path.join(state_dir, 'mel_model.json'))); T = json.load(open(os.path.join(state_dir, 'mel_tokens.json')))
    return M, Guard(T['loops'])


def gen_wav(state_dir, path, bpm, key, seed, dens='m', mode='minor'):
    """→ (path, log) или (None, log) если модели нет / все попытки отвергнуты guard'ом (тогда вызывающий берёт synth_mel)"""
    try: M, G = load(state_dir)
    except Exception as e: return None, dict(ok=False, err='нет модели: %s' % str(e)[:80])
    seq, ch, lg = gen_notes(M, G, seed, mode, dens)
    if not seq: return None, lg
    render(path, bpm, key, seq, ch, seed, mode); return path, lg
