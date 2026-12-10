#!/usr/bin/env python3
"""Выбор лучшего варианта озвучки на строку: Whisper (small, ru) -> WER с транслитом к тому, что произнесено; при близких оценках — короче по времени (темп ближе к рэпу, меньше растяжение).
python3 tools/rapfit_pick.py cands.json pick.json [--model small]
cands.json: {"L1": [{"file": ..., "text": "произнесённый текст", "align": "json ElevenLabs (необязательно)"}, ...], ...}   -> pick.json (по одному кандидату на строку) + wer.json рядом
Только локальные файлы; тексты песни остаются в /tmp."""
import sys, os, json
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(ROOT, 'server', 'daw')); sys.path.insert(0, os.path.join(ROOT, 'tools'))
import asr_meter as M, rapfit as R

cands = json.load(open(sys.argv[1])); model = sys.argv[sys.argv.index('--model') + 1] if '--model' in sys.argv else 'small'; pick, rep = {}, {}
for lid, L in cands.items():
    best = None; rep[lid] = []
    for c in L:
        x, sr = M.load_any(c['file']); h = M.transcribe(x, sr, 'ru', model); w = R.wer_translit(c['text'], h)
        rep[lid].append(dict(file=os.path.basename(c['file']), wer=round(w, 3), hyp=h, dur=round(len(x) / sr, 2)))
        sc = w + .02 * len(x) / sr
        if best is None or sc < best[0] - 1e-9: best = (sc, c, w)
    pick[lid] = best[1]; pick[lid]['wer'] = round(best[2], 3)
json.dump(pick, open(sys.argv[2], 'w'), ensure_ascii=False, indent=1); json.dump(rep, open(os.path.splitext(sys.argv[2])[0] + '_wer.json', 'w'), ensure_ascii=False, indent=1)
print({k: v['wer'] for k, v in pick.items()}, 'mean %.3f' % (sum(v['wer'] for v in pick.values()) / len(pick)))
