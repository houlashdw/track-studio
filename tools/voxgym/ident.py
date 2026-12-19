"""Проверка: без opts.vgp и с vgp=умолчания звук побитово равен прежнему index.html (git HEAD до правки).
python3 tools/voxgym/ident.py <app_старый> [seeds]"""
import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import env, texts, numpy as np
old = sys.argv[1]; seeds = [int(x) for x in (sys.argv[2] if len(sys.argv) > 2 else '101,102,103').split(',')]
a = env.Env(old); b = env.Env(env.APP); ok = True
for i, s in enumerate(seeds):
    for lang, T, pr in (('ru', texts.RU[i], ['phonk', 'trap', 'lofi'][i % 3]), ('en', texts.EN[i], ['rage', 'drill', 'hyper'][i % 3])):
        ra = a.episode(pr, s, T, lang, None, win=12); rb = b.episode(pr, s, T, lang, None, win=12); rc = b.episode(pr, s, T, lang, dict(env.DEFAULT), win=12)
        e1 = float(np.abs(ra['mix'] - rb['mix']).max()); e2 = float(np.abs(ra['mix'] - rc['mix']).max())
        print(f'{pr} {lang} seed {s}: без vgp макс.разн {e1:.3g}; vgp=умолчания {e2:.3g}'); ok &= (e1 == 0 and e2 == 0)
print('ОК: побитово' if ok else 'РАЗЛИЧИЯ')
