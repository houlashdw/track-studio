#!/usr/bin/env python3
"""Считает дешёвые признаки каждого сэмпла из app/smp и дописывает их в app/smp/index.json (идемпотентно).
pk — пик дБ, rm — RMS дБ первых 120 мс, dc — спад до -35 дБ от пика (мс), ct — спектральный центроид (Гц), lo — доля энергии <150 Гц,
br — доля энергии >5 кГц, tn — «тональность» 0..1 (1 − плоскость спектра), bz — 1, если в НЧ-огибающей (ФНЧ 220 Гц ×2, RMS 25 мс) за первые 70 мс два пика (двойной удар внутри сэмпла; v32), g — множитель выравнивания громкости внутри роли.
Использование: python3 tools/build_feat.py"""
import json, os, numpy as np, soundfile as sf
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app', 'smp'); IX = os.path.join(D, 'index.json')
ix = json.load(open(IX)); SR = 44100
def feat(x, sr):
    if len(x) < 64: x = np.pad(x, (0, 64 - len(x)))
    pk = float(np.abs(x).max()) + 1e-9; n = int(.12 * sr); seg = x[:n]; rm = float(np.sqrt(np.mean(seg ** 2)) + 1e-9)
    w = int(.01 * sr); env = np.sqrt(np.convolve(x ** 2, np.ones(w) / w, 'same')); i0 = int(np.argmax(env)); thr = env[i0] * 10 ** (-35 / 20)
    below = np.where(env[i0:] < thr)[0]; dc = (below[0] if len(below) else len(env) - i0) / sr * 1000
    m = min(len(x), 8192); S = np.abs(np.fft.rfft(x[:m] * np.hanning(m))) ** 2 + 1e-18; fr = np.fft.rfftfreq(m, 1 / sr); tot = S.sum()
    ct = float((fr * S).sum() / tot); lo = float(S[fr < 150].sum() / tot); br = float(S[fr > 5000].sum() / tot)
    k = (fr > 30) & (fr < 12000); fl = float(np.exp(np.mean(np.log(S[k]))) / np.mean(S[k])); tn = float(np.clip(1 - fl ** .25, 0, 1))
    hz = 0.
    o = min(int(.03 * sr), max(0, len(x) - 4096 - 1000)); y = x[o:o + 4096]
    if len(y) >= 3000 and np.abs(y).max() > 1e-3:
        ac = np.correlate(y, y, 'full')[len(y) - 1:]; ac = ac / (ac[0] + 1e-12); lag = np.arange(len(ac)); k2 = (lag > sr / 800) & (lag < sr / 25)
        j = np.argmax(np.where(k2, ac, -1)); hz = sr / j if ac[j] > .6 else 0.
    bz = 0
    try:
        from scipy.signal import lfilter
        b_ = 1 - np.exp(-2 * np.pi * 220 / sr); y1 = lfilter([b_], [1, -(1 - b_)], x); y2 = lfilter([b_], [1, -(1 - b_)], y1); h = int(.002 * sr); w2 = int(.025 * sr); cs = np.concatenate([[0], np.cumsum(y2 ** 2)])
        nn = max(0, (len(y2) - w2) // h); e = np.array([np.sqrt((cs[i * h + w2] - cs[i * h]) / w2) for i in range(nn)]) if nn > 8 else np.zeros(8); g0 = e.max() + 1e-12
        pkk = [i for i in range(3, len(e) - 3) if e[i] >= e[i - 3:i + 4].max() and e[i] > .2 * g0]
        for a_, b2 in zip(pkk, pkk[1:]):
            if (b2 - a_) * h / sr < .07 and e[a_:b2 + 1].min() < .6 * min(e[a_], e[b2]) and e[b2] > .5 * e[a_]: bz = 1; break
    except Exception: pass
    return dict(bz=bz, pk=round(20 * np.log10(pk), 1), rm=round(20 * np.log10(rm), 1), dc=int(min(dc, 5000)), ct=int(ct // 10 * 10), lo=round(lo, 2), br=round(br, 2), tn=round(tn, 2)), hz
R = {}
for c, v in ix.items():
    if c == '_credits': continue
    for it in v:
        x, sr = sf.read(os.path.join(D, it['f']), always_2d=True); x = x.mean(1).astype(np.float64); f, hz = feat(x, sr); it.update(f)
        R.setdefault(c, []).append(it)
for c, v in R.items():   # выравнивание: RMS роли к медиане роли, пик после усиления ≤ −1 дБ
    med = float(np.median([it['rm'] for it in v]))
    for it in v: g = 10 ** ((med - it['rm']) / 20); g = min(g, 10 ** ((-1 - it['pk']) / 20)); it['g'] = round(float(np.clip(g, .4, 2.5)), 2)
json.dump(ix, open(IX, 'w'), ensure_ascii=False, separators=(',', ':')); print('готово', sum(len(v) for c, v in R.items()), 'файлов; размер', os.path.getsize(IX) // 1024, 'КБ')
