#!/usr/bin/env python3
"""Сводка пака (только счётчики) и сборка «банка пользователя» из пака лупов.
python3 tools/bank_build.py --pack DIR --out DIR [--summary-only] [--max-mb 58] [--bars 4] [--seed 1]
Выход: summary.json (счётчики, БЕЗ имён/авторов/источников), bank.zip (bank.json + ogg/*.ogg, обезличенные id).
Банк НЕ коммитится и не публикуется: едет пользователю отдельным файлом."""
import os, sys, json, argparse, subprocess, zipfile, hashlib, random, collections
import numpy as np, soundfile as sf

NOTES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']


def hist(vals, edges):
    c = collections.Counter()
    for v in vals:
        for a, b in zip(edges[:-1], edges[1:]):
            if a <= v < b: c['%g-%g' % (a, b)] += 1; break
        else: c['other'] += 1
    return dict(c)


def summary(P, D):
    S = {'loops': len(P), 'fields': sorted({k for x in P for k in x}), 'genres': dict(collections.Counter(x.get('genre') for x in P))}
    S['roles'] = {r: sum(1 for x in P if r in (x.get('files') or {})) for r in sorted({r for x in P for r in (x.get('files') or {})})}
    S['bpm'] = hist([x['bpm'] for x in P if x.get('bpm')], [60, 80, 100, 120, 130, 140, 150, 160, 180, 220])
    S['key'] = dict(collections.Counter(str(x.get('key')) for x in P)); S['mode'] = dict(collections.Counter(str(x.get('mode')) for x in P))
    S['has_steps'] = sum(1 for x in P if x.get('steps')); S['has_b808'] = sum(1 for x in P if x.get('b808'))
    # только счётчики полей происхождения
    for k in ('src', 'author', 'license_txt'):
        vs = [x.get(k) for x in P]; S[k] = {'filled': sum(1 for v in vs if v), 'distinct': len({v for v in vs if v})}
    S['free_license'] = {'true': sum(1 for x in P if x.get('free_license')), 'false': sum(1 for x in P if not x.get('free_license'))}
    S['tag_fields'] = {k: sum(1 for x in P if x.get(k)) for k in ('has_tag', 'tag')}
    durs, bars, sr_c, ch_c = collections.defaultdict(list), [], collections.Counter(), collections.Counter()
    for x in P:
        for r, f in (x.get('files') or {}).items():
            p = os.path.join(D, f)
            if not os.path.exists(p): continue
            try: i = sf.info(p)
            except Exception: continue
            durs[r].append(i.duration); sr_c[i.samplerate] += 1; ch_c[i.channels] += 1
            if r == 'mel' and x.get('bpm'): bars.append(i.duration / (240.0 / x['bpm']))
    S['dur_s'] = {r: {'n': len(v), 'min': round(min(v), 1), 'med': round(float(np.median(v)), 1), 'max': round(max(v), 1), 'total_min': round(sum(v) / 60, 1)} for r, v in durs.items()}
    S['mel_bars'] = hist(bars, [0, 2, 4, 6, 7.5, 8.5, 12, 17, 100]); S['samplerate'] = dict(sr_c); S['channels'] = dict(ch_c)
    S['mb_total'] = round(sum(os.path.getsize(os.path.join(D, f)) for x in P for f in (x.get('files') or {}).values() if os.path.exists(os.path.join(D, f))) / 1e6, 1)
    return S


def load(p, mono=True):
    y, sr = sf.read(p, dtype='float32', always_2d=True)
    return (y.mean(1) if mono else y), sr


def rms_db(y): return 20 * np.log10(np.sqrt(np.mean(np.square(y)) + 1e-12))


def quality(y, sr):
    """доля клиппинга, доля тишины (кадры 50 мс ниже -50 дБ от пика/-45 абс), центроид"""
    pk = float(np.max(np.abs(y)) + 1e-9); clip = float(np.mean(np.abs(y) > .985 * pk)) if pk > .98 else 0.0
    n = int(sr * .05); m = len(y) // n
    fr = np.sqrt(np.mean(np.square(y[:m * n].reshape(m, n)), 1) + 1e-12); sil = float(np.mean(20 * np.log10(fr) < -48)); lo = float(rms_db(y))
    sp = np.abs(np.fft.rfft(y * np.hanning(len(y)))) ** 2; fq = np.fft.rfftfreq(len(y), 1 / sr); cen = float((sp * fq).sum() / (sp.sum() + 1e-12))
    # плоский «клиппинг»: подряд >= 3 отсчётов на пике
    flat = float(np.mean((np.abs(y[1:-1]) > .97) & (np.abs(y[:-2]) > .97) & (np.abs(y[2:]) > .97))) if pk > .97 else 0.0
    return dict(clip=clip, flat=flat, sil=sil, rms=lo, cen=cen, pk=pk)


def enc_ogg(y, sr, path, q=4):
    ch = 1 if y.ndim == 1 else y.shape[1]
    p = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'f32le', '-ar', str(sr), '-ac', str(ch), '-i', '-', '-ar', '44100', '-c:a', 'libvorbis', '-q:a', str(q), path], stdin=subprocess.PIPE)
    p.communicate(np.ascontiguousarray(y, dtype='<f4').tobytes()); return p.returncode == 0 and os.path.exists(path)


def slices(y, sr, bpm, nbar, step_bars, start_bars=0):
    bar = 240.0 / bpm * sr; out = []; b = start_bars
    while True:
        a = int(round(b * bar)); e = int(round((b + nbar) * bar))
        if e > len(y) + int(.04 * sr): break
        out.append((b, y[a:min(e, len(y))])); b += step_bars
    return out


def build(P, D, O, max_mb, bars, seed, stereo_mel):
    R = random.Random(seed); os.makedirs(os.path.join(O, 'ogg'), exist_ok=True)
    cand = []
    for x in P:
        bpm = x.get('bpm'); F = x.get('files') or {}
        if not bpm or not (60 <= bpm <= 220): continue
        for role, nb, q in (('mel', bars, 4), ('drum', 2, 3)):
            f = F.get('mel' if role == 'mel' else 'drums')
            if not f or not os.path.exists(os.path.join(D, f)): continue
            try: y, sr = load(os.path.join(D, f), mono=not (role == 'mel' and stereo_mel))
            except Exception: continue
            ym = y if y.ndim == 1 else y.mean(1)
            for b, seg in slices(y, sr, bpm, nb, nb):
                sm = seg if seg.ndim == 1 else seg.mean(1)
                if len(sm) < sr * 0.5: continue
                qa = quality(sm, sr)
                if qa['rms'] < -42 or qa['sil'] > .25 or qa['flat'] > .002 or qa['clip'] > .004: continue
                cand.append(dict(role=role, bpm=float(bpm), key=x.get('key') if role == 'mel' else None, mode=x.get('mode') if role == 'mel' else None,
                                 bars=nb, seg=seg, sr=sr, q=q, qa=qa, loop=x['id'], genre=x.get('genre')))
    R.shuffle(cand)
    # не более 2 кусков на лупу и роль → разнообразие; затем по бюджету
    cnt = collections.Counter(); sel = []
    for c in cand:
        k = (c['loop'], c['role'])
        if cnt[k] >= 2: continue
        c['rank'] = cnt[k]; cnt[k] += 1; sel.append(c)
    sel.sort(key=lambda c: c['rank'])   # сначала по одному куску с каждой лупы (разнообразие), остаток бюджета — вторые куски
    items, total, ids = [], 0, list(range(1, len(sel) + 1)); R.shuffle(ids)
    for c, n in zip(sel, ids):
        seg, sr = c['seg'], c['sr']; sm = seg if seg.ndim == 1 else seg.mean(1)
        g = 10 ** ((-20.0 - rms_db(sm)) / 20); y = seg * g; pk = float(np.max(np.abs(y)) + 1e-9)
        if pk > .95: y = y * (.95 / pk)
        ff = int(.006 * sr); w = np.ones(len(y), 'f4'); w[:ff] = np.linspace(0, 1, ff); w[-ff:] = np.linspace(1, 0, ff)
        y = y * (w if y.ndim == 1 else w[:, None])
        rid = '%s%04d' % ('m' if c['role'] == 'mel' else 'd', n); path = os.path.join(O, 'ogg', rid + '.ogg')
        if not enc_ogg(y, sr, path, c['q']): continue
        sz = os.path.getsize(path)
        if total + sz > max_mb * 1e6: os.remove(path); continue
        total += sz; ym = y if y.ndim == 1 else y.mean(1); qa = quality(ym, sr)
        items.append(dict(id=rid, role=c['role'], bpm=round(c['bpm'], 2), key=c['key'], mode=c['mode'], bars=c['bars'], dur=round(len(y) / sr, 3),
                          ch=1 if y.ndim == 1 else y.shape[1], cen=round(qa['cen']), rms=round(qa['rms'] , 1), gain=round(float(20 * np.log10(g)), 1), kb=round(sz / 1024)))
    items.sort(key=lambda z: z['id'])
    json.dump({'v': 1, 'n': len(items), 'items': items}, open(os.path.join(O, 'bank.json'), 'w'), separators=(',', ':'))
    zp = os.path.join(O, 'bank.zip')
    with zipfile.ZipFile(zp, 'w', zipfile.ZIP_STORED) as z:
        z.write(os.path.join(O, 'bank.json'), 'bank.json')
        for it in items: z.write(os.path.join(O, 'ogg', it['id'] + '.ogg'), 'ogg/' + it['id'] + '.ogg')
    st = {'cand': len(cand), 'selected_pre_budget': len(sel), 'items': len(items), 'mel': sum(1 for i in items if i['role'] == 'mel'), 'drum': sum(1 for i in items if i['role'] == 'drum'),
          'zip_mb': round(os.path.getsize(zp) / 1e6, 1), 'mel_bpm': hist([i['bpm'] for i in items if i['role'] == 'mel'], [60, 80, 100, 120, 130, 140, 150, 160, 180, 220]),
          'mel_mode': dict(collections.Counter(str(i['mode']) for i in items if i['role'] == 'mel')), 'mel_key': dict(collections.Counter(str(i['key']) for i in items if i['role'] == 'mel')),
          'cen_mel': [int(np.percentile([i['cen'] for i in items if i['role'] == 'mel'] or [0], p)) for p in (10, 50, 90)],
          'distinct_loops': len({c['loop'] for c in sel}), 'max_per_loop': max(cnt.values()) if cnt else 0}
    return st


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--pack', required=True); ap.add_argument('--out', required=True)
    ap.add_argument('--summary-only', action='store_true'); ap.add_argument('--max-mb', type=float, default=58); ap.add_argument('--bars', type=int, default=4)
    ap.add_argument('--seed', type=int, default=1); ap.add_argument('--stereo-mel', action='store_true')
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
    P = json.load(open(os.path.join(a.pack, 'pack.json')))
    S = summary(P, a.pack); json.dump(S, open(os.path.join(a.out, 'summary.json'), 'w'), indent=1); print(json.dumps(S, ensure_ascii=False)[:3000])
    if not a.summary_only:
        B = build(P, a.pack, a.out, a.max_mb, a.bars, a.seed, a.stereo_mel); json.dump(B, open(os.path.join(a.out, 'bank_stats.json'), 'w'), indent=1); print(json.dumps(B))
