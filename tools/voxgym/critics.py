"""vox gym: критики. Каждый считает по АУДИО (стем голоса, стем музыки, микс), а не по плану движка. Движок даёт только: текст/слова окна (что надо спеть), ключ трека.
Выход: словарь критиков 0..1 + сырые метрики + итоговая награда. Критики ≠ уши: это прокси.
Зависимости: numpy, scipy, librosa, pyloudnorm, onnxruntime, sherpa-onnx (Whisper, /root/asr_models), DNSMOS (dev-only, см. README: код MIT, модели CC-BY-4.0; файл в ~/.cache/voxgym)."""
import os, sys, re, hashlib, warnings, difflib
import numpy as np
warnings.filterwarnings('ignore')
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import asr_meter as am
import scipy.signal as ss
import librosa, pyloudnorm as pyln
DNSMOS_PATH = os.environ.get('DNSMOS_ONNX', os.path.expanduser('~/.cache/voxgym/sig_bak_ovr.onnx'))
W = {'intel': .30, 'rhythm': .14, 'key': .10, 'natural': .16, 'mos': .10, 'mix': .20}
def clip(x, a=0., b=1.): return float(min(b, max(a, x)))
def trap(x, a, b, c, d):
    """трапеция: 0 при x<=a, 1 на [b,c], 0 при x>=d"""
    if x <= a or x >= d: return 0.
    if x < b: return (x - a) / (b - a)
    if x <= c: return 1.
    return (d - x) / (d - c)
def rs(x, sr, to):
    if sr == to: return x.astype(np.float32)
    from math import gcd
    g = gcd(int(sr), int(to)); return ss.resample_poly(x, to // g, sr // g).astype(np.float32)
def bpf(x, sr, lo, hi, o=4):
    sos = ss.butter(o, [lo / (sr / 2), min(hi, sr / 2 * .98) / (sr / 2)], 'band', output='sos'); return ss.sosfilt(sos, x).astype(np.float32)
def frames_rms(x, n):
    k = len(x) // n; return np.sqrt((x[:k * n].reshape(k, n) ** 2).mean(1) + 1e-14)
def wnorm(w): return re.sub(r'[^a-zа-я]', '', w.lower().replace('ё', 'е'))
def words_in_window(ep):
    """группы слов окна по нотам: [{w, a, b}] (секунды в стеме). Используется только как «что надо спеть» (текст задан нами)."""
    sr = ep['sr']; dur = ep['vx'].size / sr; g = []; cur = None
    for n in ep['notes']:
        a = n['t'] - ep['t0']
        if a < -.05 or a > dur - .1 or not n.get('w'): continue
        k = (n.get('ph'), n.get('wi'))
        if cur is None or cur['k'] != k: cur = {'k': k, 'w': wnorm(n['w']), 'a': a, 'b': a + n['d']}; g.append(cur)
        else: cur['b'] = a + n['d']
    return [x for x in g if len(x['w']) >= 2]
# ------------------------------------------------------------ ASR
am._variants = lambda w, lang: [' ' + w]   # одно написание на слово: вдвое быстрее, для сравнения θ достаточно
_WS = {}
def intelligibility(ep, model='base', mix_too=False, rng=None):
    sr = ep['sr']; vx = ep['vx']; lang = ep['lang']; grp = words_in_window(ep)
    out = {'n_words': len(grp)}
    if len(grp) < 4: out.update(cs_top1=0., cs_p=0., recall=0., score=0.); return out
    # 1) закрытый набор: по сегментам слов (6–10 слов), кандидаты = слова окна
    uniq = []; [uniq.append(g['w']) for g in grp if g['w'] not in uniq]
    h = int(hashlib.md5((str(ep['seed']) + ep['profile']).encode()).hexdigest()[:6], 16); R = np.random.RandomState(h)
    cands = sorted(uniq)[:]; 
    if len(cands) > 8: cands = sorted(R.choice(cands, 8, replace=False).tolist())
    segs = [g for g in grp if g['w'] in cands]; R.shuffle(segs); segs = segs[:7]
    ws = _WS.get(model) or _WS.setdefault(model, am.WScorer(model)); items = []
    for g in segs:
        a = max(0, int((g['a'] - .06) * sr)); b = min(vx.size, int((g['b'] + .12) * sr)); items.append((g['w'], rs(vx[a:b], sr, 16000), 16000))
    try:
        scs = [ws.scores(x, s_, lang, cands) for _, x, s_ in items]
        mu = {c: float(np.mean([sc[c] for sc in scs])) for c in cands}; top = []; pt = []
        for (ref, _, _), sc in zip(items, scs):
            v = np.array([sc[c] - mu[c] for c in cands]); pz = np.exp((v - v.max()) * 3.); pz /= pz.sum(); ti = cands.index(ref)
            top.append(float(np.argmax(v) == ti)); pt.append(float(pz[ti]))
        chance = 1. / max(2, len(cands)); out['cs_top1'] = float(np.mean(top)); out['cs_p'] = float(np.mean(pt)); out['chance'] = chance
        cs = clip((.5 * out['cs_top1'] + .5 * out['cs_p'] - chance) / (1 - chance))
    except Exception as e:
        out['cs_err'] = str(e)[:80]; cs = 0.
    # 2) свободная расшифровка кусками 7 с: доля слов окна, найденных в расшифровке (по порядку)
    exp = [g['w'] for g in grp]; hyp = []; step = int(5 * sr)
    for i in range(0, vx.size, step):
        ch = vx[i:i + step]
        if len(ch) < sr or frames_rms(ch, 2205).max() < 1e-3: continue
        hyp += [wnorm(w) for w in am.transcribe(rs(ch, sr, 16000), 16000, lang, model).split()]
    hyp = [w for w in hyp if w]; sm = difflib.SequenceMatcher(None, exp, hyp, autojunk=False)
    # нечёткое совпадение слов: ru/en слова считаем совпавшими при сходстве >=.8
    used = set(); m = 0
    for w in exp:
        best = None; bs = 0
        for j, hw in enumerate(hyp):
            if j in used: continue
            s_ = difflib.SequenceMatcher(None, w, hw).ratio()
            if s_ > bs: bs, best = s_, j
        if bs >= .8: m += 1; used.add(best)
    out['recall'] = m / len(exp); out['hyp_n'] = len(hyp)
    if mix_too:
        hm = []; mixm = rs(ep['mix'].mean(0), sr, 16000)
        for i in range(0, mixm.size, 5 * 16000): hm += [wnorm(w) for w in am.transcribe(mixm[i:i + 5 * 16000], 16000, lang, model).split()]
        used = set(); m2 = 0
        for w in exp:
            best = None; bs = 0
            for j, hw in enumerate(hm):
                if j in used: continue
                s_ = difflib.SequenceMatcher(None, w, hw).ratio()
                if s_ > bs: bs, best = s_, j
            if bs >= .8: m2 += 1; used.add(best)
        out['recall_mix'] = m2 / len(exp)
    out['score'] = clip(.4 * cs + .6 * clip(out['recall'] / .8))
    return out
# ------------------------------------------------------------ ритм
def drum_onsets(mx, sr):
    """кик/снейр по АУДИО музыки: низкая полоса (кик) и совместный рост 200–450 Гц × 2.5–7 кГц (снейр/клэп); возвращает (кик, снейр) в секундах"""
    x = rs(mx, sr, 22050); s2 = 22050; hop = 128
    def env(b):
        S = np.abs(librosa.stft(bpf(x, s2, *b), n_fft=1024, hop_length=hop)) ** 2; f = np.maximum(0, np.diff(np.log1p(S * 1e3), axis=1)).sum(0); return np.concatenate([[0], f])
    lo = env((35, 150)); a = env((200, 450)); b = env((2500, 7000)); sn = a * b
    def peaks(e, pct, md):
        e = np.asarray(e, dtype=np.float64); thr = float(np.percentile(e, pct)); p = librosa.util.peak_pick(e, pre_max=6, post_max=6, pre_avg=12, post_avg=12, delta=float(thr * .1), wait=int(md * s2 / hop)); p = [i for i in p if e[i] > thr]; return np.array(p, dtype=np.float64) * hop / s2
    return peaks(lo, 90, .12), peaks(sn, 91, .2)
def rhythm(ep):
    sr = ep['sr']; vx = rs(ep['vx'], sr, 22050); hop = 128
    k, s = drum_onsets(ep['mx'], sr); T = np.sort(np.concatenate([k, s]))
    oenv = librosa.onset.onset_strength(y=bpf(vx, 22050, 150, 8000), sr=22050, hop_length=hop, n_fft=1024)
    on = librosa.onset.onset_detect(onset_envelope=oenv, sr=22050, hop_length=hop, backtrack=False, delta=.06, wait=3)
    if len(on) < 8 or len(T) < 8: return {'score': 0., 'n_on': int(len(on)), 'n_T': int(len(T))}
    t = on * hop / 22050; st = oenv[on]; strong = t[st >= np.median(st)]
    def hit(tt): 
        i = np.searchsorted(T, tt); l = np.abs(tt - T[np.clip(i - 1, 0, len(T) - 1)]); r = np.abs(tt - T[np.clip(i, 0, len(T) - 1)]); return (np.minimum(l, r) <= .025).mean()
    h = float(hit(strong)); h_all = float(hit(t)); R = np.random.RandomState(7); base = float(np.mean([hit(strong + R.uniform(.05, .45)) for _ in range(40)]))
    return {'score': clip((h - base) / max(.1, 1 - base) / .6), 'hit': h, 'hit_all': h_all, 'rand': base, 'n_on': int(len(on)), 'n_T': int(len(T))}
# ------------------------------------------------------------ высота / естественность
def pitch_stats(ep):
    sr = ep['sr']; vx = rs(ep['vx'], sr, 22050); hop = 256
    f0, vf, vp = librosa.pyin(vx, fmin=80, fmax=600, sr=22050, frame_length=1024, hop_length=hop, fill_na=np.nan)
    act = frames_rms(vx, hop); n = min(len(f0), len(act)); f0, act = f0[:n], act[:n]; thr = max(10 ** (-48 / 20), act.max() * 10 ** (-40 / 20)); active = act > thr
    voiced = ~np.isnan(f0) & active
    out = {'voiced_frac': float(voiced.sum() / max(1, active.sum())), 'n_active': int(active.sum())}
    info = ep['info'].get('vox') or {}; root = info.get('root'); sc = info.get('sc')
    cents = np.where(voiced, 1200 * np.log2(np.where(voiced, f0, 440) / 440.), 0.)
    if root is not None and sc and voiced.sum() > 30:
        pcs = np.array([(root + x) % 12 for x in sc]); m = 69 + cents[voiced] / 100.; d = np.abs(((m[:, None] - pcs[None, :]) + 6) % 12 - 6).min(1) * 100
        inkey = float((d <= 40).mean()); chance = min(1., len(pcs) * 80 / 1200.); out['inkey'] = inkey; out['key_chance'] = chance; out['key_score'] = clip((inkey - chance) / (1 - chance) / .8)
    else: out['key_score'] = 0.
    # шероховатость: отклонение от скользящей медианы внутри серий озвончённых кадров
    dev = []; flat = 0; tot = 0; jump = 0
    idx = np.where(voiced)[0]
    if len(idx):
        runs = np.split(idx, np.where(np.diff(idx) > 1)[0] + 1)
        for r in runs:
            if len(r) < 9: continue
            c = cents[r]; med = ss.medfilt(c, 9); dev += list(c - med); d1 = np.abs(np.diff(c)); jump += int((d1 > 200).sum()); tot += len(d1); flat += int((d1 < 1.5).sum())
    out['jit_cents'] = float(np.std(dev)) if dev else 0.; out['jump_frac'] = jump / max(1, tot); out['flat_frac'] = flat / max(1, tot)
    # HNR по автокорреляции на озвончённых кадрах
    hn = []
    for i in np.where(voiced)[0][::3]:
        a = i * hop; seg = vx[a:a + 1024]
        if len(seg) < 1024: continue
        seg = seg - seg.mean(); ac = np.correlate(seg, seg, 'full')[1023:]; lag = int(22050 / f0[i]); lo, hi = max(20, lag - 4), min(len(ac) - 1, lag + 4)
        if hi <= lo or ac[0] <= 0: continue
        r = np.clip(ac[lo:hi].max() / ac[0], 1e-3, .999); hn.append(10 * np.log10(r / (1 - r)))
    out['hnr'] = float(np.median(hn)) if hn else 0.
    return out
def clicks(ep):
    sr = ep['sr']; x = ep['vx']; d = np.diff(x); a = np.abs(d); n = int(.02 * sr); loc = np.sqrt(np.convolve(d * d, np.ones(n) / n, 'same') + 1e-12)
    c = (a > 12 * loc) & (a > .03); c = int(np.sum(c & ~np.roll(c, 1))); return c / (len(x) / sr / 60.)
def natural(ep, ps):
    jit = trap(ps['jit_cents'], 1.5, 5, 40, 90); hn = clip((ps['hnr'] - 3) / 12.); cl = float(np.exp(-clicks(ep) / 20.))
    flat = 1 - clip((ps['flat_frac'] - .55) / .4); jmp = 1 - clip(ps['jump_frac'] / .05); vf = clip(ps['voiced_frac'] / .6)
    return {'score': float(np.mean([jit, hn, cl, flat, jmp, vf])), 'jit': jit, 'hnr': hn, 'clicks_pm': clicks(ep), 'flat': flat, 'jump': jmp}
# ------------------------------------------------------------ MOS (DNSMOS, только dev)
_DN = {}
def dnsmos(ep):
    if not os.path.exists(DNSMOS_PATH): return {'score': 0., 'ok': 0}
    import onnxruntime as ort
    if 'o' not in _DN: _DN['o'] = ort.InferenceSession(DNSMOS_PATH)
    x = rs(ep['vx'], ep['sr'], 16000); r = np.sqrt((x ** 2).mean()) + 1e-9; x = x * (.05 / r); L = int(9.01 * 16000)
    while len(x) < L: x = np.concatenate([x, x])
    sg = []; ov = []
    for i in range(0, len(x) - L + 1, 16000 * 3):
        s_, b_, o_ = _DN['o'].run(None, {'input_1': x[i:i + L][None].astype(np.float32)})[0][0]
        sg.append(np.poly1d([-0.08397278, 1.22083953, 0.0052439])(s_)); ov.append(np.poly1d([-0.06766283, 1.11546468, 0.04602535])(o_))
    return {'score': clip((np.mean(ov) - 1.5) / 2.), 'ovrl': float(np.mean(ov)), 'sig': float(np.mean(sg)), 'ok': 1}
# ------------------------------------------------------------ микс
def mixcrit(ep):
    sr = ep['sr']; vx = ep['vx']; mx = ep['mx']; n = int(.1 * sr)
    bv = frames_rms(bpf(vx, sr, 1000, 4000), n); bm = frames_rms(bpf(mx, sr, 1000, 4000), n); k = min(len(bv), len(bm)); bv, bm = bv[:k], bm[:k]
    act = bv > max(bv.max() * .1, 1e-5); vm = float(np.median(20 * np.log10(bv[act] / (bm[act] + 1e-9)))) if act.sum() > 5 else -30.
    mono = ep['mix']; m = pyln.Meter(sr); lufs = float(m.integrated_loudness(mono.T.astype(np.float64)))
    tp = float(20 * np.log10(np.abs(ss.resample_poly(mono, 4, 1, axis=1)).max() + 1e-9)); clipn = int((np.abs(mono) >= .9995).sum())
    s_vm = trap(vm, 0., 3., 6.5, 11.); s_l = trap(lufs, -15., -11.5, -9., -6.); s_tp = 1 - clip((tp + .8) / 1.3); s_c = float(np.exp(-clipn / 5.))
    return {'score': .55 * s_vm + .2 * s_l + .15 * s_tp + .1 * s_c, 'vm_db': vm, 'lufs': lufs, 'tp': tp, 'clips': clipn}
def presence(ep):
    sr = ep['sr']; vx = ep['vx']; r = frames_rms(vx, int(.05 * sr)); thr = max(10 ** (-50 / 20), r.max() * 10 ** (-45 / 20)); ok = 0; tot = 0
    for n in ep['notes']:
        a = int((n['t'] - ep['t0']) / .05); b = int((n['t'] - ep['t0'] + n['d']) / .05)
        if a < 0 or b >= len(r) or b <= a: continue
        tot += 1; ok += int(r[a:b + 1].max() > thr)
    return ok / tot if tot else 0.
def evaluate(ep, model='base', full=False, ref_nwords=None):
    c = {}; raw = {}
    raw['intel'] = intelligibility(ep, model, mix_too=full); c['intel'] = raw['intel']['score']
    raw['rhythm'] = rhythm(ep); c['rhythm'] = raw['rhythm']['score']
    ps = pitch_stats(ep); raw['pitch'] = ps; c['key'] = ps['key_score']
    raw['natural'] = natural(ep, ps); c['natural'] = raw['natural']['score']
    raw['mos'] = dnsmos(ep); c['mos'] = raw['mos']['score']
    raw['mix'] = mixcrit(ep); c['mix'] = raw['mix']['score']
    pr = presence(ep); raw['presence'] = pr; cov = 1.
    if ref_nwords: cov = min(1., raw['intel']['n_words'] / max(1, ref_nwords)) ** 2; raw['cov'] = cov
    mult = clip(pr / .7) ** 2 * cov
    reward = sum(W[k] * c[k] for k in W) * mult
    return {'reward': float(reward), 'critics': {k: float(v) for k, v in c.items()}, 'mult': float(mult), 'raw': raw}
