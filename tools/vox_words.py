#!/usr/bin/env python3
"""Тест-режим ясности вокалоид-голоса (не виден в приложении): тот же формантный голос произносит тест-слова (en/ru), ASR (tools/asr_meter.py) считает долю узнанных слов.
Запуск: python3 tools/vox_words.py [--app app] [--out /tmp/vw] [--model base] [--V '{"alt":1}'] [--seeds 3] [--save-dir папка_wav]
Условия: sung (поётся, ноты 56–61, слог 0,3 с) / spoken (речевая высота ~110 Гц, слог 0,13 с) x raw / bus (эквалайзер шины).  Слова — свои тестовые (en: hello, one two three, music, light, night;
ru: привет, один два три, музыка, свет, ночь), фонемы → слоги простым отображением (WORDS ниже): онсет, гласная, дифтонг, кода. Старый v11 берёт «ближайшие» из своих 9 согласных (кластеры → последняя, коды отбрасываются).
Печатает таблицу и итог: узнано (точное совпадение), средний WER, символьное сходство; плюс акустика: HNR гласных, пик/шум. Для сравнения с v11: --app /tmp/base/app (git worktree HEAD~, в нём добавлен voxSay)."""
import sys, os, json, base64, argparse, threading, http.server, functools
import numpy as np, soundfile as sf
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import asr_meter as AM
from playwright.sync_api import sync_playwright
ap = argparse.ArgumentParser(); ap.add_argument('--app', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app')); ap.add_argument('--out', default='/tmp/vw'); ap.add_argument('--model', default='base')
ap.add_argument('--V', default='{}'); ap.add_argument('--seeds', type=int, default=3); ap.add_argument('--save-dir', default=''); ap.add_argument('--quiet', action='store_true'); ap.add_argument('--json', default=''); ap.add_argument('--m', type=float, default=0); ap.add_argument('--fast', action='store_true', help='без свободной расшифровки'); ap.add_argument('--conds', default='sung:0,sung:1,spoken:0,spoken:1')
A = ap.parse_args(); os.makedirs(A.out, exist_ok=True)
def S(on='', v='a', v2=None, cod=''): return {'on': on, 'v': v, 'v2': v2, 'cod': cod}
WORDS = {
 'en': {'hello': [S('h', 'e'), S('l', 'o', 'u')], 'one two three': None, 'music': [S('m y', 'u'), S('z', 'i', None, 'k')], 'light': [S('l', 'a', 'i', 't')], 'night': [S('n', 'a', 'i', 't')]},
 'ru': {'привет': [S('p r', 'i'), S('v', 'e', None, 't')], 'один два три': None, 'музыка': [S('m', 'u'), S('z', 'i'), S('k', 'a')], 'свет': [S('s v', 'e', None, 't')], 'ночь': [S('n', 'o', None, 'ch')]},
}
WORDS['en'].update({'fire': [S('f', 'a', 'i', 'r')], 'moon': [S('m', 'u', None, 'n')], 'dance': [S('d', 'e', None, 'n s')], 'rain': [S('r', 'e', 'i', 'n')], 'love': [S('l', 'a', None, 'v')]})
WORDS['ru'].update({'огонь': [S('', 'a'), S('g', 'o', None, 'n')], 'луна': [S('l', 'u'), S('n', 'a')], 'дождь': [S('d', 'o', None, 'sh t')], 'любовь': [S('l y', 'u'), S('b', 'o', None, 'v')], 'море': [S('m', 'o'), S('r', 'e')]})
WORDS['en']['one two three'] = [S('w', 'a', None, 'n'), S('t', 'u'), S('th r', 'i')]
WORDS['ru']['один два три'] = [S('', 'a'), S('d', 'i', None, 'n'), S('d v', 'a'), S('t r', 'i')]
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a, **k): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=os.path.abspath(A.app))); threading.Thread(target=srv.serve_forever, daemon=True).start()
url = f'http://127.0.0.1:{srv.server_port}/index.html'
SR = 44100; Vo = json.loads(A.V); CD = [(c.split(':')[0], int(c.split(':')[1])) for c in A.conds.split(',')]
JS = "([w,o])=>TSL.voxSay(w,o)"
def f32(b): return np.frombuffer(base64.b64decode(b), dtype=np.float32)
def acf_hnr(x, f0, sr=SR):
    x = x[int(.1 * sr):int(.45 * sr)]; x = x - x.mean(); n = len(x); ac = np.correlate(x, x, 'full')[n - 1:]; ac /= ac[0] + 1e-20; lo = int(sr / (f0 * 1.06)); hi = int(sr / (f0 / 1.06)); r = ac[lo:hi + 1].max(); r = min(max(r, 1e-3), .9999); return 10 * np.log10(r / (1 - r))
res = {}; rows = []
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox']); pg = b.new_page(); errs = []; pg.on('pageerror', lambda e: errs.append(str(e)[:200]))
    pg.goto(url); pg.wait_for_function('!!window.TSL', timeout=30000)
    for lang in ('en', 'ru'):
        ws = [{'id': k, 'syl': v} for k, v in WORDS[lang].items()]
        for mb in A.conds.split(','):
            mode, bus = mb.split(':'); bus = int(bus)
            if True:
                items = []
                for sd in range(A.seeds):
                    o = {'mode': mode, 'bus': bus, 'V': Vo, 'seed': sd}
                    o['m'] = (A.m or (58 if mode == 'sung' else 46)) + [0, 1.6, -1.4, .8][sd % 4]
                    out = pg.evaluate(JS, [ws, o])
                    for w in ws:
                        x = f32(out[w['id']]); items.append((w['id'], x, SR))
                        if A.save_dir and sd == 0: os.makedirs(A.save_dir, exist_ok=True); sf.write(f'{A.save_dir}/{lang}_{mode}_{"bus" if bus else "raw"}_{w["id"].replace(" ", "_")}.wav', x, SR)
                rate, wer, cs, rr = AM.words_score(items, lang, A.model) if not A.fast else (0, 0, 0, []); cset = AM.closed_set(items, lang, list(WORDS[lang]), A.model); res[(lang, mode, bus)] = (rate, wer, cs, rr, cset)
    # акустика: HNR гласных (удержанные ноты, m=57)
    ws = [{'id': v, 'syl': [S('', v)]} for v in 'aiueo']; hn = []; fl = []
    for sd in range(2):
        out = pg.evaluate(JS, [ws, {'mode': 'sung', 'bus': 0, 'V': Vo, 'seed': sd, 'm': 57}])
        for v in 'aiueo':
            x = f32(out[v]); hn.append(acf_hnr(x, 440 * 2 ** ((57 - 69) / 12)))
    b.close()
for k in sorted(res):
    rate, wer, cs, rr, cset = res[k]
    if not A.quiet: print(f'{k[0]} {k[1]:6s} {"bus" if k[2] else "raw"}: закрытый набор {cset[0]*100:3.0f} % P(истина) {cset[1]:.2f} маржа {cset[2]:+.2f} | своб. расшифровка {rate*100:3.0f} % WER {wer:.2f} сходство {cs:.2f}')
    if not A.quiet and not A.fast and k[1] == 'sung' and k[2] == 1:
        seen = {}
        for r in rr: seen.setdefault(r[0], []).append(r[1])
        for w, hs in seen.items(): print(f'     {w!r} -> {hs}')
tot = lambda lang, f: float(np.mean([res[(lang, m, bb)][f] for m, bb in CD]))
summ = {'en_rate': tot('en', 0), 'ru_rate': tot('ru', 0), 'en_wer': tot('en', 1), 'ru_wer': tot('ru', 1), 'en_sim': tot('en', 2), 'ru_sim': tot('ru', 2), 'hnr_db': float(np.mean(hn)), 'sung_en': 0.0, 'sung_ru': 0.0,
        'cs_en': float(np.mean([res[('en', m, bb)][4][0] for m, bb in CD])), 'cs_ru': float(np.mean([res[('ru', m, bb)][4][0] for m, bb in CD])), 'p_en': float(np.mean([res[('en', m, bb)][4][1] for m, bb in CD])), 'p_ru': float(np.mean([res[('ru', m, bb)][4][1] for m, bb in CD])),
        'mg_en': float(np.mean([res[('en', m, bb)][4][2] for m, bb in CD])), 'mg_ru': float(np.mean([res[('ru', m, bb)][4][2] for m, bb in CD]))}
print(f'ОПОЗНАНИЕ в закрытом наборе (шанс 10 %): en {summ["cs_en"]*100:.0f} % (P {summ["p_en"]:.2f}, маржа {summ["mg_en"]:+.2f}) / ru {summ["cs_ru"]*100:.0f} % (P {summ["p_ru"]:.2f}, маржа {summ["mg_ru"]:+.2f})')
print(f'ИТОГ ({os.path.basename(os.path.dirname(os.path.abspath(A.app)))}, V={Vo}): своб. расшифровка en {summ["en_rate"]*100:.0f} % / ru {summ["ru_rate"]*100:.0f} % (поётся en {summ["sung_en"]*100:.0f} / ru {summ["sung_ru"]*100:.0f}); WER en {summ["en_wer"]:.2f} / ru {summ["ru_wer"]:.2f}; сходство en {summ["en_sim"]:.2f} / ru {summ["ru_sim"]:.2f}; HNR {summ["hnr_db"]:.1f} дБ; ошибки страницы {errs}')
if A.json: json.dump(summ, open(A.json, 'w'))
