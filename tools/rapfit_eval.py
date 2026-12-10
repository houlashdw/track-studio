#!/usr/bin/env python3
"""Оценка прогона rapfit одной строкой: listen.py (json) + WER с транслитом + попадание ударных слогов.
python3 tools/rapfit_eval.py <out_dir> <spoken_ref.txt> [--ref-orig исходный_текст.txt]   (спокен-ref = как озвучено: английские слова кириллицей)"""
import sys, os, json, subprocess
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(ROOT, 'server', 'daw')); sys.path.insert(0, os.path.join(ROOT, 'tools'))
import rapfit as R

d, ref = sys.argv[1], sys.argv[2]
subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'listen.py'), d + '/mix.mp3', '--voice', d + '/vox_fx.mp3', '--music', d + '/beat.mp3', '--text', ref, '--lang', 'ru', '--model', 'small', '--json', d + '/listen.json'], capture_output=True)
L = json.load(open(d + '/listen.json')); rep = json.load(open(d + '/report.json')); a = L['asr']
w = R.wer_translit(open(ref, encoding='utf8').read().replace('\n', ' '), a['hyp'])
vm = L['voice_vs_music']; vr = L['voice_rhythm']; lo = L['loudness']
row = dict(wer_listen=round(a['wer'], 3), wer_translit=round(w, 3), stressed_on_hit=round(rep['hit']['stressed_on_hit'], 3), on_grid_40ms=round(vr.get('on_grid_40ms', 0), 3), near_kick_snare_40ms=round(vr.get('near_kick_snare_40ms', 0), 3),
           vox_minus_music_1_4k=round(vm['voice_minus_music_1_4k_db'], 1), lu_diff=vm['lu_diff'], mask_frac=round(vm['mask_frac'], 2), lufs=lo['lufs'], true_peak=lo['true_peak'], clip=lo['clip_samples'])
print(json.dumps(row, ensure_ascii=False))
