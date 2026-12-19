#!/usr/bin/env python3
"""held-out оценка: baseline vs θ из search.json (или нескольких) на других сидах/текстах/профилях; 'small' ASR + расшифровка микса.
python3 tools/voxgym/final.py --search DIR/search.json [DIR2/search.json ...] --out OUT [--workers 2 --model small --win 28 --samples]"""
import os, sys, json, argparse, time, multiprocessing as mp
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import numpy as np, search, env
def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--search', nargs='+', required=True); ap.add_argument('--out', required=True); ap.add_argument('--workers', type=int, default=2); ap.add_argument('--model', default='small'); ap.add_argument('--win', type=float, default=28.); ap.add_argument('--use', default='best', help='best | mean'); ap.add_argument('--samples', action='store_true')
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True); cands = {}
    for p in a.search:
        S = json.load(open(p)); cands[os.path.basename(os.path.dirname(os.path.abspath(p)))] = S['theta_mean' if a.use == 'mean' and 'theta_mean' in S else 'theta']
    # лучший по обучению среди островов определяется снаружи; тут оцениваем все кандидаты
    ho = search.pool_cases('held'); ctx = mp.get_context('spawn'); P = ctx.Pool(a.workers, search._init, (a.win,)); res = {}
    def run(name, th):
        tasks = [{'theta': th, 'case': c, 'model': a.model, 'full': True, 'tag': f'{name}_{c["id"]}', 'keep': os.path.join(a.out, 'wav') if a.samples else None} for c in ho]; return P.map(search._run, tasks, chunksize=1)
    t = time.time(); res['baseline'] = run('baseline', None)
    for n, th in cands.items(): res[n] = run(n, th)
    out = {n: {'mean': search.mean_critics(r), 'cases': {e['case']: {'critics': e['critics'], 'reward': e['reward'], 'raw_intel': e['raw']['intel'], 'raw_mix': e['raw']['mix'], 'raw_rhythm': e['raw']['rhythm'], 'raw_pitch': e['raw']['pitch'], 'raw_nat': e['raw']['natural'], 'mos': e['raw']['mos']} for e in r}} for n, r in res.items()}
    out['_thetas'] = cands; out['_sec'] = time.time() - t; out['_win'] = a.win; out['_model'] = a.model
    json.dump(out, open(os.path.join(a.out, 'final.json'), 'w'), ensure_ascii=False, indent=1)
    b = out['baseline']['mean']
    for n in res:
        m = out[n]['mean']; print(n, ' '.join(f'{k}={m[k]:.3f}' + ('' if n == 'baseline' else f'({m[k] - b[k]:+.3f})') for k in m), flush=True)
    P.close(); P.join()
if __name__ == '__main__': main()
