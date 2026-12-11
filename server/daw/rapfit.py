"""rapfit: «озвучка -> посадка слогов на сетку бита». Речь (ElevenLabs / Chatterbox / любой TTS) режется на слоги и растягивается так, чтобы ударные слоги
легли на кик/снейр/сильные доли, остальное — на 1/16; высота не меняется (rubberband --timemap, R2). Хук = повтор той же раскладки.
Вход: аудио строк (+ необязательно посимвольные тайминги ElevenLabs), события бита (local_beat: kick/snare/lead/sections/bpm). Выход: дорожка голоса (WAV 44.1 кГц) + отчёт.
Только numpy/scipy/librosa/soundfile + rubberband CLI."""
import os, re, json, subprocess, tempfile, functools, math
import numpy as np, soundfile as sf, librosa
from scipy.signal import butter, sosfilt, find_peaks

SR = 44100
HW = 3.4   # вес выигрыша за ударный слог на сильном слоте
SWING_ON = False   # rapmel включает: нечётные 1/16 сдвигаются как в самом бите
CFG = dict(start_db=18, gap_k=(1.0, 1.0), cons_k=(.8, 1.2), rb=[])   # настройки растяжения (для экспериментов)
VOW_RU = 'аеёиоуыэюяАЕЁИОУЫЭЮЯ'
STOP_RU = set('в на и а но же ли бы к с у о за по от из до не ни да то ей ей я ты он она мы вы их им нас вас что как или для про при без над под об со во'.split())


# ---------- текст -> слоги ----------
def tokens(text):
    """слова текста: [(слово, [индексы символов гласных-ядер в исходной строке], ...)]. Кириллица: гласная = слог; латиница: группы гласных (немое e на конце — нет)."""
    out = []
    for m in re.finditer(r"[A-Za-zА-Яа-яЁё]+", text):
        w = m.group(); nuc = []
        if re.search(r'[А-Яа-яЁё]', w):
            nuc = [m.start() + i for i, ch in enumerate(w) if ch in VOW_RU]
        else:
            lw = w.lower()
            if lw.isupper() or (w.isupper() and len(w) <= 3):   # аббревиатура: по букве (W — 3 слога «дабл-ю»)
                nuc = [m.start() + i for i in range(len(w))]
            else:
                grp = [g for g in re.finditer(r'[aeiouy]+', lw)]
                if len(grp) > 1 and lw.endswith('e') and grp[-1].end() == len(lw) and grp[-1].end() - grp[-1].start() == 1: grp = grp[:-1]
                nuc = [m.start() + g.start() for g in grp] or [m.start()]
        if nuc: out.append((w, nuc))
    return out


def text_syllables(text):
    """-> список слогов [{w: номер слова, ch: индекс символа ядра, word: слово, first/last: бул, mono: бул}]"""
    S = []
    for wi, (w, nuc) in enumerate(tokens(text)):
        for k, c in enumerate(nuc):
            S.append(dict(w=wi, ch=c, word=w, first=k == 0, last=k == len(nuc) - 1, mono=len(nuc) == 1, k=k, n=len(nuc)))
    return S


# ---------- огибающие и ядра слогов ----------
def _bp(x, sr, lo, hi):
    return sosfilt(butter(4, [lo, hi], 'band', fs=sr, output='sos'), x)


def envelopes(x, sr, hop=.005):
    """dB-огибающие: полная (e_f) и «гласная» полоса 250–2800 Гц (e_n), шаг hop секунд"""
    H = int(sr * hop); k = len(x) // H
    def rms(y):
        r = np.sqrt((y[:k * H].reshape(k, H) ** 2).mean(1) + 1e-12); return 20 * np.log10(r)
    ef = rms(x); en = rms(_bp(x, sr, 250, min(2800, sr / 2 - 100)))
    sm = lambda v, n: np.convolve(np.pad(v, (n // 2, n - 1 - n // 2), mode='edge'), np.ones(n) / n, 'valid')
    return sm(ef, 3), sm(en, 5), hop


def find_nuclei(x, sr, want=0):
    """гласные ядра по огибающей: [{a: начало слога, v: начало гласной, p: пик, e: конец звука, db, prom}] (секунды)"""
    ef, en, hop = envelopes(x, sr); mx = en.max()
    L = len(en)
    for prom in (2.2, 1.6, 1.1, .7, .45):   # в быстрой речи гласные сливаются: понижаем порог, пока пиков не станет хотя бы по числу слогов текста
        pk, pr = find_peaks(en, prominence=prom, distance=max(1, int(.05 / hop)), height=mx - 32)
        if len(pk) >= want: break
    N = []
    for n, i in enumerate(pk):
        # слева/справа: пока полная огибающая выше пика −14 дБ и не дошли до соседнего пика
        lo = pk[n - 1] if n else 0; hi = pk[n + 1] if n + 1 < len(pk) else L - 1
        a = i
        while a > lo and ef[a - 1] > ef[i] - CFG['start_db']: a -= 1
        e = i
        while e < hi and ef[e + 1] > ef[i] - 14: e += 1
        v = i
        while v > a and en[v - 1] > en[i] - 6: v -= 1
        N.append(dict(i=int(i), a=a, v=v, p=int(i), e=e, db=float(en[i]), prom=float(pr['prominences'][n])))
    # границы между соседями: тишина (щель) -> e/a по краям, иначе общий минимум полосы «гласных»
    for n in range(len(N) - 1):
        A, B = N[n], N[n + 1]
        m = A['p'] + int(np.argmin(en[A['p']:B['p'] + 1]))
        if A['e'] >= B['a']:   # непрерывная речь: граница в долине
            A['e'] = B['a'] = m
        else:
            A['e'] = min(A['e'], m); B['a'] = max(B['a'], m)
        if B['a'] > B['v']: B['v'] = B['a']
    for q in N:
        for k in ('a', 'v', 'p', 'e'): q[k] = float(q[k] * hop)
    return N, dict(ef=ef, en=en, hop=hop)


def match_nuclei(N, E, tsyl):
    """сопоставить пики аудио (N) и ожидаемые времена слогов текста (E): выравнивание с пропусками. -> список len(E) из индекса пика или None"""
    m, n = len(N), len(E); P = np.array([q['p'] for q in N]) if m else np.zeros(0)
    INF = 1e9; C = np.full((n + 1, m + 1), INF); B = np.zeros((n + 1, m + 1), int); C[0, 0] = 0
    for i in range(n + 1):
        for j in range(m + 1):
            c = C[i, j]
            if c >= INF: continue
            if i < n and j < m:   # слог i <-> пик j
                d = abs(E[i] - P[j]) / .12; cc = c + d * d * .5 - .12 * min(N[j]['prom'], 12)
                if cc < C[i + 1, j + 1]: C[i + 1, j + 1] = cc; B[i + 1, j + 1] = 0
            if i < n:   # слог без пика (синтетическое ядро)
                cc = c + 2.2
                if cc < C[i + 1, j]: C[i + 1, j] = cc; B[i + 1, j] = 1
            if j < m:   # лишний пик (шум, раздвоение гласной)
                cc = c + .9 - .08 * min(N[j]['prom'], 12)
                if cc < C[i, j + 1]: C[i, j + 1] = cc; B[i, j + 1] = 2
    i, j = n, m; res = [None] * n
    while i > 0 or j > 0:
        b = B[i, j]
        if i > 0 and j > 0 and b == 0: res[i - 1] = j - 1; i -= 1; j -= 1
        elif i > 0 and b == 1: i -= 1
        else: j -= 1
    return res


def analyze(path, text, align=None):
    """-> dict(x, sr, syl=[{...время a/v/p/e, stress}], words, n_text, n_peaks, n_synth, dur, t0, t1). align — ElevenLabs alignment {characters, character_start_times_seconds, character_end_times_seconds}"""
    x, sr = sf.read(path, always_2d=True); x = x.mean(1).astype(np.float32)
    if sr != SR: x = librosa.resample(x, orig_sr=sr, target_sr=SR, res_type='soxr_hq'); sr = SR
    pk = np.abs(x).max(); x = x / pk * .9 if pk > 0 else x
    TS = text_syllables(text)
    if not TS: raise ValueError('нет слогов в «%s»' % text[:20])
    N, env = find_nuclei(x, sr, len(TS))
    # ожидаемые времена слогов
    if align and align.get('characters') and ''.join(align['characters']) == text:
        st = np.array(align['character_start_times_seconds'], float); en_ = np.array(align['character_end_times_seconds'], float)
        E = [float((st[s['ch']] + en_[s['ch']]) / 2) for s in TS]
    else:
        t_a, t_b = (N[0]['p'], N[-1]['p']) if len(N) > 1 else (0., len(x) / sr)
        c0, c1 = TS[0]['ch'], TS[-1]['ch']
        E = [t_a + (s['ch'] - c0) / max(1, c1 - c0) * (t_b - t_a) for s in TS]
    M = match_nuclei(N, E, TS); syl = []
    for j, s in enumerate(TS):
        if M[j] is not None:
            q = dict(N[M[j]]); q['synth'] = False
        else:
            p = E[j]; q = dict(a=p - .06, v=p - .03, p=p, e=p + .06, db=-40., prom=0., synth=True)
        q.update(s); syl.append(q)
    # монотонность: a<=v<=p<=e<=a[next]
    for j, q in enumerate(syl):
        q['p'] = max(q['p'], syl[j - 1]['p'] + .03) if j else q['p']
        q['v'] = min(max(q['v'], q['a']), q['p']); q['e'] = max(q['e'], q['p'] + .02)
        if j: q['a'] = max(q['a'], syl[j - 1]['e']) if q['a'] < syl[j - 1]['e'] else q['a']
    for j in range(len(syl) - 1):
        a, b = syl[j], syl[j + 1]
        if a['e'] > b['a']: m_ = (a['e'] + b['a']) / 2; a['e'] = b['a'] = m_
        b['v'] = max(b['v'], b['a']); b['p'] = max(b['p'], b['v'] + .005); a['p'] = min(a['p'], a['e'] - .005)
    # ударение: внутри слова — слог с максимальным (пик дБ + длительность), односложные — если слово не служебное и ≥3 букв
    for q in syl: q['sc'] = q['db'] + 14 * (q['e'] - q['a'])
    byw = {}
    for q in syl: byw.setdefault(q['w'], []).append(q)
    for w, L in byw.items():
        if len(L) > 1:
            best = max(L, key=lambda q: q['sc'])
            for q in L: q['stress'] = q is best
        else:
            q = L[0]; q['stress'] = len(q['word']) >= 3 and q['word'].lower() not in STOP_RU
    sig = np.where(env['ef'] > env['ef'].max() - 38)[0]
    return dict(x=x, sr=sr, syl=syl, n_text=len(TS), n_peaks=len(N), n_synth=sum(q['synth'] for q in syl), dur=len(x) / sr,
                t0=float(sig[0] * env['hop']) if len(sig) else 0., t1=float(sig[-1] * env['hop']) if len(sig) else len(x) / sr)


# ---------- сетка бита ----------
class Grid:
    def __init__(self, ev, secs=None):
        self.bpm = float(ev['bpm']); self.bar = 240 / self.bpm; self.step = self.bar / 16
        self.sections = [(s['name'], s['t0'], s['t1']) for s in ev['sections']]
        nb = int(round(self.sections[-1][2] / self.bar)) + 1; n = nb * 16
        self.kick = np.zeros(n); self.snare = np.zeros(n); self.lead = np.zeros(n); self.ktime = {}; self.stime = {}
        for t, v in ev['kick']:
            s = int(round(t / self.step))
            if s < n and abs(t - s * self.step) < .04 and v > .3: self.kick[s] = max(self.kick[s], v); self.ktime[s] = t
        for t, v in ev['snare']:
            s = int(round(t / self.step))
            if s < n and abs(t - s * self.step) < .04 and v > .3: self.snare[s] = max(self.snare[s], v); self.stime[s] = t
        for t, d, m, v in ev.get('lead', []):
            s = int(round(t / self.step))
            if s < n and s * self.step <= t + .03: self.lead[s] = max(self.lead[s], v)
        self.n = n
        # swing по биту: медианный сдвиг нечётных 1/16 у кика/лида (доля шага), ограничен 0..0.2
        off = []
        for k in ('kick', 'lead'):
            for e in ev.get(k, []):
                t = e[0]; q = int(round(t / self.step))
                if q % 2 == 1 and abs(t - q * self.step) < .45 * self.step: off.append((t - q * self.step) / self.step)
        self.swing = float(np.clip(np.median(off), 0, .2)) if len(off) > 8 else 0.

    def strength(self, s):
        """сила слота s (абсолютный индекс 1/16) для ударного слога"""
        if s < 0 or s >= self.n: return 0.
        v = 0.
        if self.kick[s] > 0: v = max(v, 2.6 + .8 * self.kick[s])
        if self.snare[s] > 0: v = max(v, 3.0 + .6 * self.snare[s])
        if s % 16 == 0: v = max(v, 2.2)
        elif s % 8 == 0: v = max(v, 1.4)
        elif s % 4 == 0: v = max(v, .9)
        elif s % 2 == 0: v = max(v, .35)
        return v + .5 * self.lead[s]

    def hit(self, s): return max(self.kick[s] > 0, self.snare[s] > 0) if 0 <= s < self.n else False

    def slot_time(self, s):
        """время слота: у кика/снейра — реальное время события (±10 мс «живости»), иначе точная сетка"""
        if s in self.ktime and self.kick[s] > 0: return self.ktime[s]
        if s in self.stime and self.snare[s] > 0: return self.stime[s]
        return (s + (self.swing if (s % 2 == 1 and SWING_ON) else 0.)) * self.step


# ---------- раскладка строки ----------
def layout_line(syl, grid, s0, B, rbars=(.8, .9, 1.0, 1.1, 1.25, 1.4, 1.6, 1.85, 2.1), maxgap=9, pref=None):
    """слоги -> слоты (абсолютные индексы 1/16) в окне [s0, s0+16*B). Возвращает (cost, slots, r̄). Стоимость: ударные слоги на сильных слотах — выигрыш,
    растяжение слога относительно единого коэффициента r̄ — штраф, окно заполняется (штраф за пустую хвостовую часть)"""
    S = len(syl); W = 16 * B; best = (1e18, None, None)
    nat = [syl[j + 1]['a'] - syl[j]['a'] for j in range(S - 1)]
    nat = [max(.05, g) for g in nat]
    st = [bool(q['stress']) for q in syl]
    for rb in rbars:
        # DP: slot -> cost для слога j
        INF = 1e18; D = [dict() for _ in range(S)]; P = [dict() for _ in range(S)]
        for s in range(0, min(7, W - 1)):
            sw = grid.strength(s0 + s); c = -HW * sw if st[0] else .5 * (grid.hit(s0 + s))
            D[0][s] = c + .08 * s + (pref(s0 + s) if pref else 0); P[0][s] = None
        for j in range(1, S):
            for sp, cp in D[j - 1].items():
                for g in range(1, maxgap + 1):
                    s = sp + g
                    if s > W - 2: break
                    r = g * grid.step / nat[j - 1]; lr = math.log(r / rb)
                    c = cp + 2.2 * lr * lr + (9 if (r > 2.6 or r < .45) else 0) + (.7 if (g >= 5) else 0)
                    sw = grid.strength(s0 + s); c += -HW * sw if st[j] else (.45 if grid.hit(s0 + s) else 0)
                    if pref: c += pref(s0 + s)
                    if s not in D[j] or c < D[j][s]: D[j][s] = c; P[j][s] = sp
        if not D[S - 1]: continue
        for s, c in D[S - 1].items():
            fill = (W - 2 - s) / W; cc = c + 4.0 * fill * fill + 5.0 * math.log(rb) ** 2
            if cc < best[0]:
                sl = [s]; j = S - 1
                while j > 0: sp = P[j][sl[-1]]; sl.append(sp); j -= 1
                best = (cc, [s0 + k for k in reversed(sl)], rb)
    return best


def plan_section(lines, grid, t0, t1, cache=None, pref=None, gap_pen=.8):
    """lines: [(id, syl)] — строки секции по порядку. Выбор длин (1|2 такта) и пауз (0|1 такт) так, чтобы секция заполнилась ровно. -> [(id, bar0, B, slots, rb, cost)]"""
    b0 = int(round(t0 / grid.bar)); nb = int(round((t1 - t0) / grid.bar)); L = len(lines); cache = {} if cache is None else cache
    def lc(i, b, B):
        k = (lines[i][0], b, B)
        if k not in cache: cache[k] = layout_line(lines[i][1], grid, (b0 + b) * 16, B, pref=pref[i] if isinstance(pref, (list, tuple)) else pref)
        return cache[k]
    @functools.lru_cache(None)
    def go(i, b):
        if i == L: return (0.0 if b >= nb - 2 or True else 1e9) + .6 * max(0, nb - b), ()
        best = (1e18, ())
        for gap in (0, 1):
            for B in (1, 2):
                if b + gap + B > nb: continue
                c, sl, rb = lc(i, b + gap, B)
                if sl is None: continue
                r, rest = go(i + 1, b + gap + B)
                tot = c + r + gap_pen * gap
                if tot < best[0]: best = (tot, ((lines[i][0], b + gap, B, tuple(sl), rb, round(c, 2)),) + rest)
        return best
    tot, pl = go(0, 0)
    if not pl: raise RuntimeError('секция не заполняется')
    return [dict(id=p[0], bar=b0 + p[1], B=p[2], slots=list(p[3]), rb=p[4], cost=p[5]) for p in pl]


def plan_fixed(lines, grid, t0, B=2, pref=None):
    """хук: фиксированные 2 такта на строку, подряд"""
    b0 = int(round(t0 / grid.bar)); out = []
    for i, (lid, syl) in enumerate(lines):
        c, sl, rb = layout_line(syl, grid, (b0 + i * B) * 16, B, pref=pref)
        out.append(dict(id=lid, bar=b0 + i * B, B=B, slots=list(sl), rb=rb, cost=round(c, 2)))
    return out


# ---------- растяжение ----------
def warp_line(an, slots, grid, out_wav, vcl=.5):
    """аудио строки -> WAV, где слоги стоят в слотах. Возвращает (t_place: время начала файла на шкале бита, список времён якорей). Якорь слога = начало слога (взрыв/щелевая)
    +40 % пути до гласной (не более 25 мс) — p-центр. Согласная растягивается слабо, гласная — основная масса растяжки."""
    x, sr, syl = an['x'], an['sr'], an['syl']; S = len(syl)
    T = []
    for j, q in enumerate(syl):
        T.append(grid.slot_time(slots[j]))
    src, dst = [], []
    pre = min(.04, syl[0]['a'])
    a0 = syl[0]['a']; ts0 = a0 - pre
    def anc(q): return q['a'] + min(.025, .4 * max(0., q['v'] - q['a']))
    knots = [(ts0, 0.0)]
    t_base = T[0] - (anc(syl[0]) - ts0)   # время файла 0 на шкале бита
    for j, q in enumerate(syl):
        An = anc(q); Tj = T[j] - t_base
        knots.append((An, Tj))
        # гласная начинается через c' после якоря; конец звука — через w'
        nxt_a = anc(syl[j + 1]) if j + 1 < S else q['e']
        if j + 1 < S: Gj = T[j + 1] - t_base - Tj
        else:
            rl = float(np.clip(np.median([(T[k + 1] - T[k]) / max(.03, anc(syl[k + 1]) - anc(syl[k])) for k in range(S - 1)]) if S > 1 else 1., .85, 1.5)); Gj = (q['e'] - An) * rl
        c_nat = max(0., q['v'] - An); w_nat = max(.02, q['e'] - q['v']); gap = max(0., nxt_a - q['e']) if j + 1 < S else 0.
        span = (q['e'] - An) + gap; r = Gj / max(.02, span)
        cprime = c_nat * min(CFG['cons_k'][1], max(CFG['cons_k'][0], r)); gprime = gap * min(CFG['gap_k'][1], max(CFG['gap_k'][0], r))
        wprime = Gj - cprime - gprime
        if wprime < .35 * w_nat: cprime *= r; gprime *= r; wprime = Gj - cprime - gprime
        knots.append((q['v'], Tj + cprime)); knots.append((q['e'], Tj + cprime + wprime))
    # хвост: после последнего слога — 1:1
    t_end = min(len(x) / sr, syl[-1]['e'] + .25); knots.append((t_end, knots[-1][1] + (t_end - syl[-1]['e'])))
    # монотонность
    K = []
    for s_, d_ in knots:
        if K and (s_ <= K[-1][0] + 1e-4 or d_ <= K[-1][1] + 1e-4): continue
        K.append((s_, d_))
    i0 = int(K[0][0] * sr); seg = x[i0:int(K[-1][0] * sr) + 1]
    tmp = tempfile.mkdtemp(); fi, mp = os.path.join(tmp, 'i.wav'), os.path.join(tmp, 'm.txt'); sf.write(fi, seg, sr, subtype='FLOAT')
    with open(mp, 'w') as fh:
        for s_, d_ in K: fh.write('%d %d\n' % (int(round((s_ - K[0][0]) * sr)), int(round((d_ - K[0][1]) * sr))))
    total = (K[-1][1] - K[0][1])
    r = subprocess.run(['rubberband', '-q'] + CFG['rb'] + ['--timemap', mp, '-D', '%.5f' % total, fi, out_wav], capture_output=True, text=True)
    if r.returncode != 0: raise RuntimeError('rubberband: ' + r.stderr[-200:])
    ratios = [(T[j + 1] - T[j]) / max(.03, anc(syl[j + 1]) - anc(syl[j])) for j in range(S - 1)]
    return T, ratios, t_base


def render_line(an, slots, grid, work, tag):
    """-> (wav ndarray, t_place на шкале бита, T якорей, ratios)"""
    out = os.path.join(work, '%s.wav' % tag)
    T, ratios, t_base = warp_line(an, slots, grid, out)
    y, sr = sf.read(out); y = y.astype(np.float32)
    if y.ndim > 1: y = y.mean(1)
    return y, t_base, T, ratios


def build_vox(plan, an_by_id, grid, dur, work, double=None):
    """plan: [{name, items:[{id,bar,B,slots}]}] -> (vox mono 44.1k, дубль хука, события слогов [(время, ударный, секция, id)], коэффициенты растяжения)"""
    n = int((dur + 1) * SR); vox = np.zeros(n, np.float32); dbl = np.zeros(n, np.float32); ev = []; rat = []
    for si, sec in enumerate(plan):
        for k, it in enumerate(sec['items']):
            an = an_by_id[it['id']]
            y, tp, T, ratios = render_line(an, it['slots'], grid, work, 's%d_%d' % (si, k))
            i0 = int(round(tp * SR)); i0c = max(0, i0); seg = y[i0c - i0:]; n_ = min(len(seg), n - i0c); seg = seg[:n_].copy(); fade = int(.004 * SR)
            if len(seg) > 2 * fade: seg[:fade] *= np.linspace(0, 1, fade); seg[-fade:] *= np.linspace(1, 0, fade)
            vox[i0c:i0c + n_] += seg
            for q, t in zip(an['syl'], T): ev.append((float(t), bool(q['stress']), sec['name'], it['id']))
            rat += ratios
            if double and sec['name'] == 'hook': dbl[i0c:i0c + n_] += double(seg)
    return vox, dbl, ev, rat


# ---------- метрики попадания ----------
def hit_metrics(ev, grid, tol=.025):
    """ev: [(t, stress, sec, id)] время слога на шкале бита. Доля ударных на кик/снейр ±tol, любых слогов у кика/снейра ±40 мс (как listen.py), на сетке 1/16 ±40 мс"""
    hits = np.array(sorted(list(grid.ktime.values()) + list(grid.stime.values())))
    t = np.array([e[0] for e in ev]); st = np.array([e[1] for e in ev])
    d = np.abs(t[:, None] - hits[None]).min(1)
    gr = np.abs(((t / grid.step) - np.round(t / grid.step)) * grid.step)
    return dict(n=len(t), stressed=int(st.sum()), stressed_on_hit=float((d[st] < tol).mean()) if st.any() else 0., any_near_hit_40ms=float((d < .04).mean()),
                on_grid_40ms=float((gr < .04).mean()), stressed_on_strong=float(np.mean([grid.strength(int(round(x / grid.step))) >= 2.2 for x in t[st]])) if st.any() else 0.)


# ---------- разборчивость: WER с транслитом (Whisper-ru пишет английские слова латиницей, а озвучка — кириллицей) ----------
_RU = 'а б в г д е ё ж з и й к л м н о п р с т у ф х ц ч ш щ ъ ы ь э ю я'.split()
_LT = ['a', 'b', 'v', 'g', 'd', 'e', 'e', 'zh', 'z', 'i', 'y', 'k', 'l', 'm', 'n', 'o', 'p', 'r', 's', 't', 'u', 'f', 'h', 'ts', 'ch', 'sh', 'sh', '', 'y', '', 'e', 'yu', 'ya']
_TL = dict(zip(_RU, _LT))


def tl_words(t):
    t = ''.join(_TL.get(c, c) for c in t.lower()); t = re.sub(r'[^a-z0-9 ]', ' ', t); return re.sub(r'(.)\1+', r'\1', t).split()


def wer_translit(ref, hyp, thr=.72):
    """WER после транслитерации кириллицы в латиницу, слова считаются равными при похожести >= thr (difflib)"""
    import difflib
    r, h = tl_words(ref), tl_words(hyp); d = [[0] * (len(h) + 1) for _ in range(len(r) + 1)]
    for i in range(len(r) + 1): d[i][0] = i
    for j in range(len(h) + 1): d[0][j] = j
    for i in range(1, len(r) + 1):
        for j in range(1, len(h) + 1):
            e = 0 if (r[i - 1] == h[j - 1] or difflib.SequenceMatcher(None, r[i - 1], h[j - 1]).ratio() >= thr) else 1
            d[i][j] = min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + e)
    return d[len(r)][len(h)] / max(1, len(r))
