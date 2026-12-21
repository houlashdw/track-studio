#!/usr/bin/env python3
"""v61 (C): тест пути Freesound в tools/bank/grow.py на ПОДСТАВНЫХ ответах (настоящего ключа/сети нет): заголовок Authorization: Token, фильтр license:"Creative Commons 0",
отсев не-CC0 / голосов / без превью / уже виденных, пауза между запросами (лимит 60/мин), остановка на 429, превью OGG -> банк (роль/теги/индекс/кредиты), ключ нигде не печатается,
нет ключа -> Freesound пропущен без ошибки.   python3 tools/test_fs_mock.py   (numpy, scipy, soundfile, ffmpeg)"""
import sys, os, io, json, importlib.util, urllib.request, urllib.error, urllib.parse, tempfile, shutil, contextlib, subprocess
import numpy as np, soundfile as sf
HERE = os.path.dirname(os.path.abspath(__file__)); spec = importlib.util.spec_from_file_location('grow', os.path.join(HERE, 'bank', 'grow.py')); G = importlib.util.module_from_spec(spec); spec.loader.exec_module(G)
KEY = 'MOCKKEY-0123456789abcdef'; ok_n = bad_n = 0
def chk(name, c, info=''):
    global ok_n, bad_n
    ok_n += bool(c); bad_n += (not c); print(('OK   ' if c else 'FAIL ') + name + (('  ' + str(info)) if info != '' else ''))
CC0 = G.json.load(open(os.path.join(HERE, 'bank', 'sources.json')))['freesound']['license_url']
def tone(f, d=.5, sr=44100):
    t = np.arange(int(d * sr)) / sr; return np.sin(2 * np.pi * f * t) * np.exp(-t / .15)
def ogg(x, sr=44100):
    b = io.BytesIO(); sf.write(b, x, sr, format='OGG', subtype='VORBIS'); return b.getvalue()
def noise_hit(d, hpf, tau, sr=44100):
    from scipy.signal import butter, sosfilt
    r = np.random.default_rng(3); t = np.arange(int(d * sr)) / sr; return sosfilt(butter(2, hpf, 'highpass', fs=sr, output='sos'), r.normal(0, 1, len(t))) * np.exp(-t / tau)
PREV = {'1001': ogg(tone(55, 1.0) * .9), '1002': ogg(noise_hit(.1, 7000, .02) * .6), '1003': ogg(tone(560, .4) * .8 + tone(845, .4) * .5), '1004': ogg(tone(48, 1.4) * .9), '1005': ogg(noise_hit(.3, 2000, .08) * .7)}
def result(i, name, lic=CC0, tags=('drum',), prev=True, dur=.5):
    return {'id': i, 'name': name, 'tags': list(tags), 'license': lic, 'duration': dur, 'username': 'mockuser%d' % i, 'type': 'wav', 'previews': ({'preview-hq-ogg': 'https://cdn.freesound.org/previews/%d_hq.ogg' % i, 'preview-hq-mp3': 'https://cdn.freesound.org/previews/%d_hq.mp3' % i} if prev else {})}
SEARCH = {'trap kick': [result(1001, 'trap kick 808', tags=('kick', 'trap')), result(1010, 'kick attribution', lic='http://creativecommons.org/licenses/by/4.0/'), result(1011, 'my voice kick', tags=('voice', 'kick')), result(1012, 'no preview', prev=False)],
          'trap hi hat': [result(1002, 'hat closed', tags=('hihat', 'trap')), result(1013, 'speech hat', tags=('speech',)), result(1014, 'NC hat', lic='http://creativecommons.org/licenses/by-nc/4.0/')],
          'phonk cowbell': [result(1003, 'cowbell phonk', tags=('cowbell', 'phonk'))], 'trap 808 sub': [result(1004, '808 sub', tags=('808', 'trap'))], 'trap snare': [result(1005, 'snare trap', tags=('snare', 'trap'))]}
CALLS = []; LOG_URLS = []
class Resp:
    def __init__(s, b): s.b = b
    def read(s): return s.b
def make_urlopen(fail429_at=None, bad_key=False):
    def uo(req, timeout=None):
        url = req.full_url if hasattr(req, 'full_url') else str(req); LOG_URLS.append(url); hd = {k.lower(): v for k, v in req.header_items()} if hasattr(req, 'header_items') else {}
        if '/apiv2/search/text/' in url:
            q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query); CALLS.append((q, hd))
            if bad_key or hd.get('authorization') != 'Token ' + KEY: raise urllib.error.HTTPError(url, 401, 'unauth', {}, None)
            if fail429_at is not None and len(CALLS) >= fail429_at: raise urllib.error.HTTPError(url, 429, 'too many', {}, None)
            return Resp(json.dumps({'count': 0, 'results': SEARCH.get(q['query'][0], [])}).encode())
        m = [k for k in PREV if '/%s_hq' % k in url]
        if m: assert 'authorization' not in hd, 'ключ не должен уходить на превью'; return Resp(PREV[m[0]])
        raise urllib.error.HTTPError(url, 404, 'nf', {}, None)
    return uo
cfg = json.load(open(os.path.join(HERE, 'bank', 'sources.json')))['freesound']
# --- 1. запросы и отсев
sleeps = []; real = urllib.request.urlopen; urllib.request.urlopen = make_urlopen()
try:
    cfg2 = dict(cfg); cfg2['queries'] = [q for q in cfg['queries'] if q['q'] in SEARCH]; cfg2['max_requests'] = 10
    c = G.freesound_search(cfg2, KEY, {'fs:9999'}, 50, pause=1.1, sleep=lambda s: sleeps.append(s)); ids = sorted(x['fid'] for x in c)
    chk('жанровые запросы есть в sources.json', all(any(q['q'] == k for q in cfg['queries']) for k in ['phonk cowbell', 'trap 808 sub', 'trap kick', 'drill hi hat', 'jersey club bed squeak', 'breakcore break', 'amen break']), len(cfg['queries']))
    chk('в кандидатах только CC0, без голоса/речи/без превью', ids == [1001, 1002, 1003, 1004, 1005], ids)
    chk('заголовок Authorization: Token <key>, ключа нет в URL', all(h.get('authorization') == 'Token ' + KEY for q, h in CALLS) and not any(KEY in u for u in LOG_URLS))
    chk('в запросе фильтр license:"Creative Commons 0" и page_size ≤ 150', all('Creative Commons 0' in q['filter'][0] and int(q['page_size'][0]) <= 150 for q, h in CALLS), CALLS[0][0]['filter'])
    chk('пауза между запросами ≥ 1 с (лимит 60/мин)', len(sleeps) == len(CALLS) - 1 and all(s >= 1 for s in sleeps), sleeps)
    c2 = G.freesound_search(dict(cfg2, queries=[q for q in cfg2['queries'] if q['q'] == 'trap kick']), KEY, {'fs:1001'}, 5, sleep=lambda s: None); chk('fs:1001 уже в seen -> не берётся', not [x for x in c2 if x['fid'] == 1001])
    n0 = len(CALLS); G.freesound_search(dict(cfg2, max_requests=2), KEY, set(), 50, sleep=lambda s: None); chk('потолок запросов за прогон (max_requests=2)', len(CALLS) - n0 == 2, len(CALLS) - n0)
finally: urllib.request.urlopen = real
# --- 2. 429 -> остановка
CALLS.clear(); urllib.request.urlopen = make_urlopen(fail429_at=2)
try:
    out = io.StringIO()
    with contextlib.redirect_stdout(out): c = G.freesound_search(dict(cfg, queries=[q for q in cfg['queries'] if q['q'] in SEARCH]), KEY, set(), 50, sleep=lambda s: None)
    chk('429 -> прогон Freesound останавливается, найденное сохраняется', len(CALLS) == 2 and len(c) >= 1, (len(CALLS), len(c))); chk('в логе нет ключа', KEY not in out.getvalue(), out.getvalue()[:120])
finally: urllib.request.urlopen = real
CALLS.clear(); urllib.request.urlopen = make_urlopen(bad_key=True)
try:
    out = io.StringIO()
    with contextlib.redirect_stdout(out): c = G.freesound_search(cfg, KEY, set(), 50, sleep=lambda s: None)
    chk('401 (плохой ключ) -> остановка без падения', c == [] and len(CALLS) == 1, out.getvalue().strip()[:100])
finally: urllib.request.urlopen = real
# --- 3. полный прогон main(): ключ есть / ключа нет
W = tempfile.mkdtemp(prefix='fsm_', dir='/dev/shm' if os.path.isdir('/dev/shm') else None)
try:
    def run(env_key, extra=()):
        out = os.path.join(W, 'auto'); old = sys.argv; sys.argv = ['grow.py', '--out', out, '--work', os.path.join(W, 'w'), '--only', 'freesound', '--run-files', '20', '--no-gen', *extra]
        if env_key: os.environ['FREESOUND_API_KEY'] = env_key
        else: os.environ.pop('FREESOUND_API_KEY', None)
        buf = io.StringIO(); G.time.sleep = lambda s: None
        try:
            with contextlib.redirect_stdout(buf): rc = G.main()
        finally: sys.argv = old
        return rc, buf.getvalue(), out
    urllib.request.urlopen = make_urlopen()
    try: rc, log, out = run(None)
    finally: urllib.request.urlopen = real
    chk('нет ключа: Freesound пропущен, код 0, запросов 0', rc in (0, None) and not LOG_URLS[len(LOG_URLS):] and 'freesound: кандидатов' not in log, log.strip()[-120:])
    LOG_URLS.clear(); urllib.request.urlopen = make_urlopen()
    try: rc, log, out = run(KEY)
    finally: urllib.request.urlopen = real
    idx = json.load(open(os.path.join(out, 'index.json'))); fs = [s for s in idx['sounds'] if s['s'] == 'freesound']
    chk('ключ есть: звуки добавлены в банк', rc in (0, None) and len(fs) >= 4, (len(fs), log.strip()[-160:]))
    chk('роли разумные (kick/hat/perc/808/snare)', {s['r'] for s in fs} <= {'kick', 'hat', 'perc', '808', 'snare', 'clap', 'ohat', 'bass', 'fx', 'crash', 'inst'} and any(s['r'] in ('kick', '808') for s in fs), sorted((s['r'], s['t']) for s in fs))
    chk('источник Freesound: лицензия CC0, автор и id в индексе', idx['src'].get('freesound', {}).get('lic') == 'CC0' and all(s.get('fid') and s.get('u') for s in fs), idx['src'].get('freesound'))
    chk('жанровые теги сохранены (cowbell/phonk/trap)', any('cowbell' in s['t'] for s in fs) and any('trap' in s['t'] for s in fs), [s['t'] for s in fs])
    chk('CREDITS.txt упоминает Freesound', 'Freesound' in open(os.path.join(out, 'CREDITS.txt'), encoding='utf-8').read())
    chk('ключ не попал в index/registry/CREDITS/лог', not any(KEY in open(os.path.join(out, f), encoding='utf-8').read() for f in ('index.json', 'registry.json', 'CREDITS.txt')) and KEY not in log and not any(KEY in u for u in LOG_URLS))
    n1 = len(fs); LOG_URLS.clear(); urllib.request.urlopen = make_urlopen()
    try: rc, log, out = run(KEY)
    finally: urllib.request.urlopen = real
    idx = json.load(open(os.path.join(out, 'index.json'))); chk('повторный прогон: те же звуки не добавляются снова', len([s for s in idx['sounds'] if s['s'] == 'freesound']) == n1)
finally: shutil.rmtree(W, ignore_errors=True); urllib.request.urlopen = real
print(f'\nитого: {ok_n} OK, {bad_n} FAIL'); sys.exit(1 if bad_n else 0)
