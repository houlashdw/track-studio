#!/usr/bin/env python3
"""vox gym: CMA-ES по вектору θ голосового движка (см. env.THETA). Пул процессов (по Chrome на воркер).
Каждая генерация: K случаев (профиль x сид x текст) из обучающего пула; fitness кандидата = среднее (reward − baseline_reward того же случая): шум «трудности» убирается,
движок и критики детерминированы. Held-out (другие сиды/тексты/профили) считается только для лучшего θ и для baseline в конце ('small' ASR + микс-расшифровка).
python3 tools/voxgym/search.py --out DIR [--gens 8 --pop 8 --k 4 --workers 2 --island 0 --model base --win 24]   |   --final DIR  (held-out)"""
import os, sys, json, time, argparse, random, multiprocessing as mp
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import numpy as np
PROF = ['phonk', 'trap', 'lofi', 'rage', 'drill', 'hyper']
def pool_cases(kind):
    """train: сиды 101.., тексты 0–4; held-out: сиды 301.., тексты 5–9. язык чередуется по (профиль,сид) так, чтобы был и ru (живой голос), и en (формантный)"""
    base = 101 if kind == 'train' else 301; t0 = 0 if kind == 'train' else 5; out = []
    for i in range(12 if kind == 'train' else 6):
        pr = PROF[i % 6]; lang = 'ru' if (i // 6 + i) % 2 == 0 else 'en'; seed = base + i * 7
        out.append({'id': f'{kind[0]}{i}', 'profile': pr, 'seed': seed, 'lang': lang, 'ti': t0 + (i % 5)})
    return out
_E = None; _CR = None
def _init(win):
    global _E, _CR
    import env, critics; _E = env.Env(); _CR = critics; _E.win = win
def _run(task):
    import texts
    th, case, model, full, refn = task['theta'], task['case'], task['model'], task['full'], task.get('refn')
    T = (texts.RU if case['lang'] == 'ru' else texts.EN)[case['ti']]
    t0 = time.time(); ep = _E.episode(case['profile'], case['seed'], T, case['lang'], th, task.get('vstyle'), win=_E.win); t1 = time.time()
    ev = _CR.evaluate(ep, model, full=full, ref_nwords=refn); t2 = time.time()
    ev['case'] = case['id']; ev['t_sim'] = t1 - t0; ev['t_crit'] = t2 - t1; ev['nw'] = ev['raw']['intel']['n_words']; ev['wav'] = None
    if task.get('keep'):
        import soundfile as sf; os.makedirs(task['keep'], exist_ok=True); sf.write(os.path.join(task['keep'], task['tag'] + '.wav'), ep['mix'].T, ep['sr'])
        sf.write(os.path.join(task['keep'], task['tag'] + '_voice.wav'), ep['vx'], ep['sr'])
    ev['raw'] = json.loads(json.dumps(ev['raw'], default=lambda o: float(o)))
    return ev
class Runner:
    """пул процессов, переживающий падение воркера (OOM): неготовые задачи пересчитываются на новом пуле"""
    def __init__(self, workers, win, tmo=420): self.w, self.win, self.tmo = workers, win, tmo; self.ex = None; self._new()
    def _new(self):
        import concurrent.futures as cf
        if self.ex is not None:
            for p in list(getattr(self.ex, '_processes', {}).values()):
                try: p.kill()
                except Exception: pass
            self.ex.shutdown(wait=False, cancel_futures=True)
        self.ex = cf.ProcessPoolExecutor(self.w, mp_context=mp.get_context('spawn'), initializer=_init, initargs=(self.win,))
    def map(self, tasks):
        res = [None] * len(tasks)
        for rnd_ in range(4):
            idx = [i for i, r in enumerate(res) if r is None]
            if not idx: break
            fs = {i: self.ex.submit(_run, tasks[i]) for i in idx}; bad = False
            for i, f in fs.items():
                try: res[i] = f.result(timeout=self.tmo)
                except Exception as e:
                    print('эпизод', tasks[i].get('tag'), 'не вышел:', type(e).__name__, str(e)[:80], flush=True); bad = True
                    if 'Timeout' in type(e).__name__ or 'Broken' in type(e).__name__: break
            if bad or any(r is None for r in res): self._new()
        if any(r is None for r in res): raise RuntimeError('эпизоды не посчитались')
        return res
    def close(self): self._new(); self.ex.shutdown(wait=False, cancel_futures=True)
def mean_critics(evs):
    ks = list(evs[0]['critics']); d = {k: float(np.mean([e['critics'][k] for e in evs])) for k in ks}; d['reward'] = float(np.mean([e['reward'] for e in evs])); return d
def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--out', required=True); ap.add_argument('--gens', type=int, default=8); ap.add_argument('--pop', type=int, default=8); ap.add_argument('--k', type=int, default=4)
    ap.add_argument('--workers', type=int, default=2); ap.add_argument('--island', type=int, default=0); ap.add_argument('--model', default='base'); ap.add_argument('--win', type=float, default=24.)
    ap.add_argument('--sigma', type=float, default=.22); ap.add_argument('--lam', type=float, default=.03); ap.add_argument('--budget-min', type=float, default=0.)
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
    import cma, env
    P = Runner(a.workers, a.win)
    train = pool_cases('train'); rnd = random.Random(1000 + a.island); logf = open(os.path.join(a.out, 'episodes.jsonl'), 'a'); t_start = time.time(); neps = 0
    cache = {}; lp = os.path.join(a.out, 'episodes.jsonl')
    if os.path.exists(lp):   # возобновление: уже посчитанные эпизоды берём из журнала (движок и критики детерминированы, CMA с тем же seed воспроизводит тех же кандидатов)
        for l in open(lp):
            try: d = json.loads(l); cache[d['tag']] = d
            except Exception: pass
    def run(tasks):
        nonlocal neps
        todo = [t for t in tasks if not (t.get('tag') in cache and ('nw' in cache[t['tag']] or not t['tag'].startswith('base_')))]; got = {}
        if todo:
            for t, e in zip(todo, P.map(todo)):
                got[t['tag']] = e; neps += 1
                logf.write(json.dumps({'tag': t.get('tag'), 'case': e['case'], 'critics': e['critics'], 'reward': e['reward'], 'nw': e['nw'], 'theta': t['theta'], 't_sim': e['t_sim'], 't_crit': e['t_crit']}) + '\n'); logf.flush()
        r = []
        for t in tasks:
            if t['tag'] in got: r.append(got[t['tag']])
            else: d = cache[t['tag']]; r.append({'case': d['case'], 'critics': d['critics'], 'reward': d['reward'], 'nw': d.get('nw', 0), 't_sim': d['t_sim'], 't_crit': d['t_crit']})
        return r
    # baseline по всему обучающему пулу (детерминированно, один раз)
    t = time.time(); bl = run([{'theta': None, 'case': c, 'model': a.model, 'full': False, 'tag': 'base_' + c['id']} for c in train]); base = {c['id']: e for c, e in zip(train, bl)}
    print(f'baseline train: {len(bl)} эп. за {time.time() - t:.0f} с; reward ср. {np.mean([e["reward"] for e in bl]):.3f}', flush=True)
    es = cma.CMAEvolutionStrategy(env.unit_of_default(), a.sigma, {'bounds': [0, 1], 'popsize': a.pop, 'seed': 17 + a.island, 'verbose': -9})
    hist = []; best = {'fit': -1e9, 'u': env.unit_of_default()}
    for g in range(a.gens):
        cases = rnd.sample(train, a.k); X = es.ask(); tasks = []
        for i, x in enumerate(X):
            th = env.theta_from_unit(x)
            for c in cases: tasks.append({'theta': th, 'case': c, 'model': a.model, 'full': False, 'refn': base[c['id']]['nw'], 'tag': f'g{g}c{i}_{c["id"]}'})
        t = time.time(); res = run(tasks); fits = []; per = []
        for i, x in enumerate(X):
            ev = res[i * len(cases):(i + 1) * len(cases)]; imp = float(np.mean([e['reward'] - base[e['case']]['reward'] for e in ev])); u = np.array(x); reg = a.lam * float(np.mean(np.abs(2 * u - 1) ** 4))
            fits.append(imp - reg); per.append(mean_critics(ev))
        es.tell(X, [-f for f in fits]); bi = int(np.argmax(fits))
        if fits[bi] > best['fit'] - 1e9 and (best['fit'] == -1e9 or fits[bi] > best['fit']): best = {'fit': float(fits[bi]), 'u': [float(v) for v in X[bi]], 'gen': g}
        hist.append({'gen': g, 'cases': [c['id'] for c in cases], 'fit_best': float(max(fits)), 'fit_mean': float(np.mean(fits)), 'fit_med': float(np.median(fits)), 'critics_best': per[bi], 'sec': time.time() - t, 'episodes': neps})
        print(f'gen {g}: лучший прирост {max(fits):+.4f}, средний {np.mean(fits):+.4f}, эп. {neps}, {time.time() - t:.0f} с', flush=True)
        json.dump({'best': best, 'theta': env.theta_from_unit(best['u']), 'hist': hist, 'episodes': len(set(json.loads(l)['tag'] for l in open(lp))), 'keys': env.KEYS, 'sec': time.time() - t_start, 'args': vars(a)}, open(os.path.join(a.out, 'search.json'), 'w'), ensure_ascii=False, indent=1)
        if a.budget_min and (time.time() - t_start) / 60 > a.budget_min: print('бюджет времени исчерпан', flush=True); break
    # также «центр» распределения как кандидат
    json.dump({'best': best, 'theta': env.theta_from_unit(best['u']), 'theta_mean': env.theta_from_unit(es.mean), 'u_mean': [float(v) for v in es.mean], 'hist': hist, 'episodes': len(set(json.loads(l)['tag'] for l in open(lp))), 'keys': env.KEYS, 'sec': time.time() - t_start, 'args': vars(a)}, open(os.path.join(a.out, 'search.json'), 'w'), ensure_ascii=False, indent=1)
    P.close()
if __name__ == '__main__': main()
