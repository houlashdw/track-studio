#!/usr/bin/env python3
"""WER по СЕКЦИЯМ (куплет/хук окнами бита) — одна мера для rapfit/rapmel и для пения ACE: стем голоса режется по секциям beat_events, каждая расшифровывается Whisper-small (ru или en) и сравнивается (wer_translit) с текстом секции.
python3 tools/rapmel_secwer.py <stem.mp3> <beat_dir> <verse.txt> <hook.txt> [ru|en]  -> JSON {verse, hook, all, hyp...}   (тексты — файлы с строками секции; не коммитятся)"""
import sys, os, json
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(ROOT, 'server', 'daw')); sys.path.insert(0, os.path.join(ROOT, 'tools'))
import numpy as np, soundfile as sf, rapfit as R, asr_meter as A
CL = float(os.environ.get('SECWER_LEN', '7'))   # длина куска, с (для усреднения по двум нарезкам: 7 и 5.5)
stem, bd, vf, hf = sys.argv[1:5]; lang = sys.argv[5] if len(sys.argv) > 5 else 'ru'
ev = json.load(open(os.path.join(bd, 'beat_events.json'))); x, sr = sf.read(stem, always_2d=True); x = x.mean(1).astype(np.float32); out = {}; ws = {'verse': [], 'hook': []}
for s in ev['sections']:
    if s['name'] not in ws: continue
    t = max(0, s['t0'] - .2); hs = []
    while t < s['t1'] + .3:   # куски по 7 с (длинные куски Whisper «галлюцинирует»), нахлёст 1 с
        seg = x[int(t * sr):int(min(t + CL, s['t1'] + .5) * sr)]
        if len(seg) > sr: h = A.transcribe(seg, sr, lang, 'small'); hs.append(h if isinstance(h, str) else str(h))
        t += CL - 1
    h = ' '.join(hs); ref = open(vf if s['name'] == 'verse' else hf, encoding='utf8').read().replace('\n', ' ')
    rw, hw = R.tl_words(ref), R.tl_words(h); import difflib
    rec = float(np.mean([any(difflib.SequenceMatcher(None, w, v).ratio() >= .72 for v in hw) for w in rw])) if rw else 0.   # доля слов текста, найденных в расшифровке (без порядка)
    ws[s['name']].append(rec)
res = {k + '_recall': round(float(np.mean(v)), 3) for k, v in ws.items() if v}; res['all_recall'] = round(float(np.mean(ws['verse'] + ws['hook'])), 3); print(json.dumps(res))
