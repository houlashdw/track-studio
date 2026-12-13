#!/usr/bin/env python3
"""kNN-VC (bshall/knn-vc, MIT; WavLM-Large + HiFi-GAN prematched, веса с GitHub-релизов) на CPU.
python3 tools/vc_knn.py <src.wav> <ref.wav> <out_dir> [--topk 4,8,16]
src — речь-источник (16–44 кГц), ref — склейка ЦЕЛЕВОГО (сгенерированного) голоса, чем больше чистого — тем лучше. Выход: vc_k<K>.wav, timing.json."""
import sys, os, json, time, argparse
import numpy as np, soundfile as sf
ap = argparse.ArgumentParser(); ap.add_argument('src'); ap.add_argument('ref'); ap.add_argument('out'); ap.add_argument('--topk', default='4,8,16'); a = ap.parse_args()
os.makedirs(a.out, exist_ok=True)
import torch; torch.set_num_threads(os.cpu_count() or 2)
t0 = time.time(); knn = torch.hub.load('bshall/knn-vc', 'knn_vc', prematched=True, trust_repo=True, pretrained=True, device='cpu'); T = dict(load_s=round(time.time() - t0, 1))
import subprocess
def w16(p, o): subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', p, '-ac', '1', '-ar', '16000', o], check=True)
w16(a.src, '/tmp/vc_src16.wav'); w16(a.ref, '/tmp/vc_ref16.wav')
x = sf.read('/tmp/vc_ref16.wav')[0]; L = 16000 * 20; paths = []   # WavLM на всём файле = O(n^2) по памяти: режем на куски по 20 с
for i in range(0, len(x), L):
    if len(x[i:i + L]) > 16000 * 3: sf.write('/tmp/vc_ref_%03d.wav' % (i // L), x[i:i + L], 16000); paths.append('/tmp/vc_ref_%03d.wav' % (i // L))
t0 = time.time(); ms = knn.get_matching_set(paths); T['ref_feat_s'] = round(time.time() - t0, 1); T['ref_frames'] = int(ms.shape[0])
t0 = time.time(); q = knn.get_features('/tmp/vc_src16.wav'); T['src_feat_s'] = round(time.time() - t0, 1); T['src_frames'] = int(q.shape[0])
for k in [int(v) for v in a.topk.split(',')]:
    t0 = time.time(); y = knn.match(q, ms, topk=k).cpu().numpy(); T['match_k%d_s' % k] = round(time.time() - t0, 1)
    sf.write(os.path.join(a.out, 'vc_k%d.wav' % k), y, 16000)
json.dump(T, open(os.path.join(a.out, 'timing.json'), 'w')); print(T)
