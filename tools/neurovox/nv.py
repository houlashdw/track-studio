"""Прототип «нейро-вокала»: офлайн TTS (Piper/VITS через sherpa-onnx) произносит слова → WORLD (pyworld) подгоняет слоги под ноты (длительность + высота).
Только инструмент (в приложении нет). Модели: /root/nv_models (GitHub-релизы k2-fsa/sherpa-onnx tts-models). Зависимости: sherpa-onnx pyworld numpy scipy soundfile."""
import os, time, numpy as np, soundfile as sf, pyworld as pw
MODELS = os.environ.get('NV_MODELS', '/root/nv_models')
VOICES = {'en': ('vits-piper-en_US-kristin-medium', 'en_US-kristin-medium'), 'ru': ('vits-piper-ru_RU-denis-medium', 'ru_RU-denis-medium')}
_T = {}
def _load(d, n):
    if d not in _T:
        import onnxruntime as ort, json
        so = ort.SessionOptions(); so.intra_op_num_threads = 2
        _T[d] = (ort.InferenceSession(f'{MODELS}/{d}/{n}.onnx', so, providers=['CPUExecutionProvider']), json.load(open(f'{MODELS}/{d}/{n}.onnx.json')))
    return _T[d]
def phonemes(text, voice):
    """espeak-ng (CLI) → IPA; как у Piper (NFD). В приложении вместо этого нужен espeak-ng WASM или своя таблица графем→фонем."""
    import subprocess, unicodedata
    o = subprocess.run(['espeak-ng', '-q', '--ipa=3', '-v', voice, text], capture_output=True, text=True).stdout
    o = o.replace('_', '').replace('\n', ' ').replace('\u200d', '').replace('ˈ', 'ˈ'); return unicodedata.normalize('NFD', ' '.join(o.split()))
def tts(lang, text, speed=1.0, sid=0, name=None, ns=.667, nw=.8):
    d, n = (name or VOICES[lang]) if not isinstance(name, str) else (name, name.replace('vits-piper-', ''))
    sess, cfg = _load(d, n); idm = cfg['phoneme_id_map']; ph = phonemes(text, cfg['espeak']['voice'])
    ids = list(idm['^']); 
    for ch in ph:
        if ch in idm: ids += idm[ch] + idm['_']
    ids += idm['$']; t = time.time()
    feed = {'input': np.array([ids], np.int64), 'input_lengths': np.array([len(ids)], np.int64), 'scales': np.array([ns, 1.0 / speed, nw], np.float32)}
    if any(i.name == 'sid' for i in sess.get_inputs()): feed['sid'] = np.array([sid], np.int64)
    y = sess.run(None, feed)[0].squeeze().astype(np.float32); return y, cfg['audio']['sample_rate'], time.time() - t
FP = 5.0   # мс, шаг кадра WORLD
def analyze(x, sr):
    x = x.astype(np.float64); x = x / (np.abs(x).max() + 1e-9) * .9
    f0, t = pw.harvest(x, sr, f0_floor=70, f0_ceil=450, frame_period=FP); f0 = pw.stonemask(x, f0, t, sr)
    sp = pw.cheaptrick(x, f0, t, sr); ap = pw.d4c(x, f0, t, sr)
    en = 10 * np.log10(sp.sum(1) + 1e-12)   # дБ-подобная энергия кадра
    return dict(f0=f0, sp=sp, ap=ap, en=en, sr=sr, n=len(f0))
def trim(A, thr=-38):
    e = A['en']; ok = np.where(e > e.max() + thr * .5 - 0)[0]   # порог: макс - ~19 дБ в этих единицах (sum sp ~ мощность)
    ok = np.where(e > e.max() - 25)[0]; a, b = max(0, ok[0] - 1), min(A['n'], ok[-1] + 2)
    return {k: (v[a:b] if isinstance(v, np.ndarray) else v) for k, v in A.items() if k != 'n'} | {'n': b - a}
def split_syl(A, k):
    """→ список (a,b) кадров слогов: k-1 самых глубоких долин сглаженной энергии между пиками вокализованных кадров"""
    n = A['n']
    if k <= 1: return [(0, n)]
    e = A['en'].copy(); v = A['f0'] > 0; e[~v] -= 12
    from scipy.ndimage import uniform_filter1d
    s = uniform_filter1d(e, 5); mid = [i for i in range(4, n - 4) if s[i] <= s[i - 1] and s[i] <= s[i + 1]]
    # кандидаты-границы: минимумы; выбираем k-1 с равномерным распределением по глубине (просто самые глубокие, мин. 8 кадров от краёв/друг друга)
    mid.sort(key=lambda i: s[i]); cuts = []
    for i in mid:
        if all(abs(i - c) > 12 for c in cuts) and 8 < i < n - 8: cuts.append(i)
        if len(cuts) == k - 1: break
    if len(cuts) < k - 1: cuts = [int(n * (j + 1) / k) for j in range(k - 1)]
    cuts = sorted(cuts); b = [0] + cuts + [n]; return [(b[i], b[i + 1]) for i in range(k)]
def nucleus(A, a, b):
    e = A['en'][a:b]; v = A['f0'][a:b] > 0
    if not v.any(): return a + (b - a) // 3, a + 2 * (b - a) // 3
    ee = np.where(v, e, -1e9); p = int(np.argmax(ee)); thr = e[p] - 9
    i = p
    while i > 0 and v[i - 1] and e[i - 1] > thr: i -= 1
    j = p
    while j < len(e) - 1 and v[j + 1] and e[j + 1] > thr: j += 1
    return a + i, a + j + 1
def midi_hz(m): return 440 * 2 ** ((np.asarray(m, float) - 69) / 12)
def render(sylls, sr, tail=.4, vib=True, nat=.12, seed=0):
    """sylls: [{A, a, b, t0 (начало гласной, с), D (длина ноты, с), m (MIDI), m_prev}] → моно float32 (сухой голос).
    Согласный онсет предшествует t0, гласная растягивается до D - кода, высота = нота (+ ≤12 % естественной микро-интонации, вибрато 5 цент у длинных)."""
    fp = FP / 1000; T = int((max(s['t0'] + s['D'] for s in sylls) + tail) / fp) + 4; sp0 = None
    F0 = np.zeros(T); SP = None; AP = np.ones((T, sylls[0]['A']['ap'].shape[1])); cur = 0; rng = np.random.RandomState(seed)
    for s in sylls:
        A = s['A']; a, b = s['a'], s['b']; na, nb = nucleus(A, a, b); sp, ap, f0 = A['sp'], A['ap'], A['f0']
        if SP is None: SP = np.full((T, sp.shape[1]), 1e-9)
        on = list(range(a, na)); co = list(range(nb, b)); nuc = list(range(na, nb))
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
                tt = (o - t0f) * fp; g = np.clip((tt + .04) / .09, 0, 1); mm = mprev + (m - mprev) * (3 * g * g - 2 * g ** 3)   # глайд ≤90 мс от прошлой ноты
                dev = 12 * np.log2(max(f0[lo], 1) / max(np.median(f0[a:b][f0[a:b] > 0]), 1)) if (f0[a:b] > 0).any() else 0
                v = 0.05 * np.sin(2 * np.pi * 5.2 * tt) * min(1, max(0, (tt - .25) / .3)) if (vib and D >= .5) else 0
                F0[o] = midi_hz(mm + nat * dev + v)
        cur = st + len(seq)
    sil = SP[:, 0] <= 1e-9
    if SP is None: return np.zeros(int(tail * sr), np.float32)
    SP[sil] = SP[~sil].min() if (~sil).any() else 1e-9
    y = pw.synthesize(F0, SP, AP, sr, FP).astype(np.float32); return y
def f0_track(y, sr, fmin=70, fmax=700):
    import librosa
    f, v, _ = librosa.pyin(y, fmin=fmin, fmax=fmax, sr=sr, frame_length=2048); return f, v
def hnr(y, sr, f0):
    seg = y - y.mean(); n = len(seg); lag = int(sr / f0)
    if n < 3 * lag: return None
    ac = np.correlate(seg[:8192], seg[:8192], 'full')[min(n, 8192) - 1:]; r = ac[lag - 3:lag + 4].max() / (ac[0] + 1e-12); r = min(r, .999); return 10 * np.log10(r / (1 - r))
