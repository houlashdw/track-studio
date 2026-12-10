#!/usr/bin/env python3
"""Выбор варианта озвучки для мелодичного рэпа: WER (Whisper-small, транслит) + экспрессивность (размах F0 по pyin, полутоны, и динамика огибающей) — штраф за ошибки, бонус за размах, штраф за длину.
python3 tools/rapmel_pick.py cands.json pick.json [--wf .015]  (cands как у rapfit_pick) -> pick.json + pick_wer.json рядом"""
import sys, os, json
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(ROOT, 'server', 'daw')); sys.path.insert(0, os.path.join(ROOT, 'tools'))
import numpy as np, librosa, asr_meter as M, rapfit as R
cands = json.load(open(sys.argv[1])); wf = float(sys.argv[sys.argv.index('--wf') + 1]) if '--wf' in sys.argv else .015; pick, rep = {}, {}
for lid, L in cands.items():
    best = None; rep[lid] = []
    for c in L:
        x, sr = M.load_any(c['file']); h = M.transcribe(x, sr, 'ru', 'small'); w = R.wer_translit(c['text'], h)
        y = librosa.resample(x.astype(np.float32), orig_sr=sr, target_sr=16000) if sr != 16000 else x.astype(np.float32)
        f0, v, _ = librosa.pyin(y, fmin=80, fmax=600, sr=16000, frame_length=1024); f = f0[~np.isnan(f0)]
        rng = float(12 * np.log2(np.percentile(f, 95) / np.percentile(f, 5))) if len(f) > 20 else 0.
        sc = w + .02 * len(x) / sr - wf * min(rng, 14)
        rep[lid].append(dict(file=os.path.basename(c['file']), wer=round(w, 3), f0_range_st=round(rng, 1), dur=round(len(x) / sr, 2), score=round(sc, 3)))
        if best is None or sc < best[0]: best = (sc, c, w, rng)
    pick[lid] = dict(best[1]); pick[lid]['wer'] = round(best[2], 3); pick[lid]['f0_range_st'] = round(best[3], 1)
json.dump(pick, open(sys.argv[2], 'w'), ensure_ascii=False, indent=1); json.dump(rep, open(os.path.splitext(sys.argv[2])[0] + '_wer.json', 'w'), ensure_ascii=False, indent=1)
print({k: (v['wer'], v['f0_range_st']) for k, v in pick.items()}, 'mean wer %.3f range %.1f' % (np.mean([v['wer'] for v in pick.values()]), np.mean([v['f0_range_st'] for v in pick.values()])))
