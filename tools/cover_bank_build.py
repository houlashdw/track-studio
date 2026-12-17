#!/usr/bin/env python3
"""Отбор и упаковка банка обложек: python3 tools/cover_bank_build.py OUT_DIR SRC_DIR [SRC_DIR ...]  (в SRC: *.webp + meta_*.json из kaggle_flux_job.py)
Отсев: почти чёрные/пересвеченные, белые рамки, люди/текст по флагам задания + tesseract, дубликаты (pHash). Кроп 4 % по краям (рамки, подписи) -> 768, WebP q78,
индекс: f, scene, mood, style, bright, pal (5 цветов по возрастанию яркости). Итог: OUT_DIR/cNNN.webp, index.json, stats.json."""
import os, sys, json, glob, subprocess, tempfile, hashlib
import numpy as np
from PIL import Image
from scipy.fft import dct

def phash(im):
    a = np.asarray(im.convert('L').resize((32, 32), Image.LANCZOS), dtype='float64'); d = dct(dct(a, axis=0), axis=1)[:8, :8]
    return (d > np.median(d[1:].ravel())).ravel()

def pal5(im, seed=1):
    a = np.asarray(im.resize((64, 64), Image.BILINEAR), dtype='float64').reshape(-1, 3); rng = np.random.RandomState(seed)
    c = a[rng.choice(len(a), 5, replace=False)]
    for _ in range(14):
        l = np.argmin(((a[:, None] - c[None]) ** 2).sum(2), 1)
        for k in range(5):
            if (l == k).any(): c[k] = a[l == k].mean(0)
    luma = c @ [.3, .59, .11]; return [[int(round(v)) for v in c[i]] for i in np.argsort(luma)]

def ocr_words(im):
    f = tempfile.mktemp(suffix='.png'); im.convert('L').save(f)
    try: r = subprocess.run(['tesseract', f, 'stdout', '--psm', '11', 'tsv'], capture_output=True, text=True, timeout=30).stdout.splitlines()[1:]
    except Exception: return 0
    finally: os.unlink(f)
    n = 0
    for ln in r:
        c = ln.split('\t')
        try:
            if len(c) >= 12 and float(c[10]) >= 75 and sum(ch.isalnum() for ch in c[11]) >= 3: n += 1
        except ValueError: pass
    return n

def main(out, srcs):
    items = []
    for d in srcs:
        for mf in glob.glob(d + '/meta_*.json'):
            for m in json.load(open(mf)):
                f = os.path.join(d, m['id'] + '.webp')
                if os.path.exists(f): items.append((m, f))
    st = dict(total=len(items), drop={}); keep = []; hashes = []
    def drop(why): st['drop'][why] = st['drop'].get(why, 0) + 1
    for m, f in sorted(items, key=lambda x: x[0]['id']):
        if m.get('bad'): drop('person/text(job)'); continue
        im = Image.open(f).convert('RGB'); w, h = im.size; c = int(w * (.09 if m.get('style') == 'ink' else .04)); im = im.crop((c, c, w - c, h - c)).resize((768, 768), Image.LANCZOS)
        a = np.asarray(im, dtype='float32'); L = a @ [.3, .59, .11] / 255; mean = float(L.mean()); p95 = float(np.percentile(L, 95))
        if mean < .045 or p95 < .14: drop('почти чёрная'); continue
        if mean > .72 or (L > .98).mean() > .04: drop('пересвет'); continue
        e = 14; edge = np.concatenate([L[:e].ravel(), L[-e:].ravel(), L[:, :e].ravel(), L[:, -e:].ravel()]).mean()
        if edge > .6 and edge > mean * 1.8: drop('белая рамка'); continue
        if float(L.std()) < .04: drop('плоская'); continue
        if mean > .08 and min(L[:6].mean(), L[-6:].mean(), L[:, :6].mean(), L[:, -6:].mean()) < .012: drop('чёрная полоса'); continue
        if ocr_words(im) > 0: drop('текст(ocr)'); continue
        ph = phash(im)
        if any((ph != q).sum() <= 9 for q in hashes): drop('дубликат'); continue
        hashes.append(ph); keep.append((m, im, mean))
    os.makedirs(out, exist_ok=True); idx = []
    for i, (m, im, mean) in enumerate(keep):
        fn = 'c%03d.webp' % i; im.save(os.path.join(out, fn), 'WEBP', quality=78, method=6)
        idx.append(dict(f=fn, scene=m['scene'], mood=m['mood'], style=m['style'], bright=round(mean, 3), pal=pal5(im)))
    json.dump(dict(v=1, n=len(idx), model='FLUX.1-schnell', items=idx), open(out + '/index.json', 'w'), separators=(',', ':'), ensure_ascii=False)
    size = sum(os.path.getsize(os.path.join(out, x)) for x in os.listdir(out)); st.update(kept=len(idx), mb=round(size / 2**20, 2))
    for k in ('scene', 'mood', 'style'): st[k] = {}; [st[k].__setitem__(x[k], st[k].get(x[k], 0) + 1) for x in idx]
    json.dump(st, open(out + '/stats.json', 'w'), ensure_ascii=False); print(json.dumps(st, ensure_ascii=False))

if __name__ == '__main__': main(sys.argv[1], sys.argv[2:])
