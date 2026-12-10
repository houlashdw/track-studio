#!/usr/bin/env python3
"""WER по строкам (устойчивее, чем по всему стему: Whisper на длинном стеме с музыкой «галлюцинирует»): стем голоса режется по строкам плана (events_syl.json), каждая строка расшифровывается отдельно.
python3 tools/rapmel_lines.py <out_dir> <pick.json> [stem=vox_fx.mp3] [--spoken lyr_spoken.txt]   -> среднее wer_translit по строкам (все повторы), отдельно куплет/хук"""
import sys, os, json
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(ROOT, 'server', 'daw')); sys.path.insert(0, os.path.join(ROOT, 'tools'))
import numpy as np, soundfile as sf, rapfit as R, asr_meter as A
d, pk = sys.argv[1], json.load(open(sys.argv[2])); stem = sys.argv[3] if len(sys.argv) > 3 and not sys.argv[3].startswith('--') else 'vox_fx.mp3'
ev = json.load(open(d + '/events_syl.json'))['ev']; x, sr = sf.read(os.path.join(d, stem), always_2d=True); x = x.mean(1).astype(np.float32)
runs = []; cur = None
for t, st, sec, lid in ev:
    if cur and cur[0] == (sec, lid) and t - cur[2] < 1.2: cur[2] = t
    else: cur = [(sec, lid), t, t]; runs.append(cur)
res = []
for (sec, lid), t0, t1 in runs:
    seg = x[int(max(0, t0 - .25) * sr):int((t1 + .5) * sr)]; h = A.transcribe(seg, sr, 'ru', 'small'); h = h if isinstance(h, str) else str(h)
    res.append((sec, lid, R.wer_translit(pk[lid]['text'], h)))
out = dict(all=float(np.mean([w for _, _, w in res])), verse=float(np.mean([w for s, _, w in res if s == 'verse'])), hook=float(np.mean([w for s, _, w in res if s == 'hook'])), n=len(res))
print(json.dumps({k: round(v, 3) for k, v in out.items()}))
