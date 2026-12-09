#!/usr/bin/env python3
"""Опознание слов Whisper в закрытом наборе из 10 (как tools/vox_words.py) для: сырой TTS (потолок) и TTS, подогнанный под ноты (поётся, 2 высоты)."""
import sys, os, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import nv, fit, asr_meter as AM
W = {'en': [('hello', 2), ('one two three', 3), ('music', 2), ('light', 1), ('night', 1), ('fire', 1), ('moon', 1), ('dance', 1), ('rain', 1), ('love', 1)],
     'ru': [('привет', 2), ('один два три', 4), ('музыка', 3), ('свет', 1), ('ночь', 1), ('огонь', 2), ('луна', 2), ('дождь', 1), ('любовь', 2), ('море', 2)]}
for lang in ('en', 'ru'):
    cands = [w for w, k in W[lang]]; raw = []; sung = []
    for w, k in W[lang]:
        A, sp, dt, dur = fit.chunk(lang, w, k); import soundfile as sf
        x, sr, _ = nv.tts(lang, w); raw.append((w, x, sr))
        for off in (0, 1.6):
            sy = []; t = .1
            for i, (a, b) in enumerate(sp): sy.append({'A': A, 'a': a, 'b': b, 't0': t + .1, 'D': .5, 'm': 58 + off, 'm_prev': 58 + off}); t += .65
            y = nv.render(sy, A['sr']); sung.append((w, y, A['sr']))
    for name, items in (('сырой TTS', raw), ('подогнано под ноты', sung)):
        top1, p, mg, rows = AM.closed_set(items, lang, cands); print(f'{lang} {name:20s}: опознание {top1*100:3.0f} % P(истина) {p:.2f} маржа {mg:+.2f}')
