#!/usr/bin/env python3
"""held-out оценка: baseline vs θ из search.json (или нескольких) на других сидах/текстах/профилях; 'small' ASR + расшифровка микса.
python3 tools/voxgym/final.py --search DIR/search.json [DIR2/search.json ...] --out OUT [--workers 2 --model small --win 28 --samples]"""
import os, sys, json, argparse, time, multiprocessing as mp
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import numpy as np, search, env
def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--search', nargs='+', required=True); ap.add_argument('--out', required=True); ap.add_argument('--workers', type=int, default=2); ap.add_argument('--model', default='small'); ap.add_argument('--win', type=float, default=28.); ap.add_argument('--use', default='both', help='best | mean | both'); ap.add_argument('--samples', action='store_true'); ap.add_argument('--top', type=int, default=0, help='взять N островов с лучшим обучающим приростом'); ap.add_argument('--baseline-from', default='', help='взять baseline из прежнего final.json'); ap.add_argument('--ens', action='store_true', help='добавить усреднённого кандидата по островам')
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True); cands = {}
    if a.top: a.search = sorted(a.search, key=lambda p: -json.load(open(p))['best']['fit'])[:a.top]
    for p in a.search:
        S = json.load(open(p)); nm = os.path.basename(os.path.dirname(os.path.abspath(p)))
        if a.use in ('best', 'both'): cands[nm + '_best'] = S['theta']
        if a.use in ('mean', 'both') and 'theta_mean' in S: cands[nm + '_mean'] = S['theta_mean']
    if a.ens and len(a.search) > 1:
        Ss = [json.load(open(p)) for p in a.search]; cands['ens_best'] = {k: float(np.mean([S['theta'][k] for S in Ss])) for k in env.KEYS}; cands['ens_mean'] = {k: float(np.mean([S['theta_mean'][k] for S in Ss])) for k in env.KEYS}
    # лучший по обучению среди островов определяется снаружи; тут оцениваем все кандидаты
    ho = search.pool_cases('held'); P = search.Runner(a.workers, a.win); res = {}
    def run(name, th):
        tasks = [{'theta': th, 'case': c, 'model': a.model, 'full': True, 'tag': f'{name}_{c["id"]}', 'keep': os.path.join(a.out, 'wav') if a.samples else None} for c in ho]; return P.map(tasks)
    t = time.time()
    if a.baseline_from:
        B = json.load(open(a.baseline_from))['baseline']['cases']; res['baseline'] = [{'case': c, 'critics': v['critics'], 'reward': v['reward'], 'raw': {'intel': v['raw_intel'], 'mix': v['raw_mix'], 'rhythm': v['raw_rhythm'], 'pitch': v['raw_pitch'], 'natural': v['raw_nat'], 'mos': v['mos']}} for c, v in B.items()]
    else: res['baseline'] = run('baseline', None)
    for n, th in cands.items(): res[n] = run(n, th)
    out = {n: {'mean': search.mean_critics(r), 'cases': {e['case']: {'critics': e['critics'], 'reward': e['reward'], 'raw_intel': e['raw']['intel'], 'raw_mix': e['raw']['mix'], 'raw_rhythm': e['raw']['rhythm'], 'raw_pitch': e['raw']['pitch'], 'raw_nat': e['raw']['natural'], 'mos': e['raw']['mos']} for e in r}} for n, r in res.items()}
    out['_thetas'] = cands; out['_sec'] = time.time() - t; out['_win'] = a.win; out['_model'] = a.model
    json.dump(out, open(os.path.join(a.out, 'final.json'), 'w'), ensure_ascii=False, indent=1)
    b = out['baseline']['mean']
    for n in res:
        m = out[n]['mean']; print(n, ' '.join(f'{k}={m[k]:.3f}' + ('' if n == 'baseline' else f'({m[k] - b[k]:+.3f})') for k in m), flush=True)
    P.close()
if __name__ == '__main__': main()
