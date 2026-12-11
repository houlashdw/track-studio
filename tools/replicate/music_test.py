#!/usr/bin/env python3
"""Тест Replicate (minimax/music-2.5 | music-1.5): русский вокал по тексту. Токен только из REPLICATE_API_TOKEN;
текст и токен в логи не печатаются.
python3 tools/replicate/music_test.py --lyrics /tmp/lyr.txt --out /tmp/rep [--model minimax/music-2.5] [--dur 60]
Поля input: music-2.5: lyrics (1..3500, [Verse]/[Chorus]), prompt (<=2000), sample_rate, bitrate, audio_format;
music-1.5: lyrics (10..600), prompt (10..300), sample_rate, bitrate, format, output_format=url. Длительность моделью не задаётся
(--dur только подсказка в prompt для music-2.5). Вывод: URI аудио."""
import os, sys, json, time, argparse, urllib.request, urllib.error
API = 'https://api.replicate.com/v1'
TOK = os.environ.get('REPLICATE_API_TOKEN', '')
STYLE = ('dark phonk trap, 142 bpm, A# minor, heavy 808 bass, hard hi-hats, aggressive male rap vocal, '
         'Russian language lyrics, sung melodic rap, clear Russian pronunciation')
STYLE15 = 'dark phonk trap 142 bpm A# minor heavy 808 aggressive male rap vocal Russian lyrics'

def call(url, body=None, headers=None, method=None, tmo=180):
    h = {'Authorization': 'Bearer ' + TOK, 'User-Agent': 'curl/8.5.0'}; h.update(headers or {})
    r = urllib.request.Request(url, data=body, headers=h, method=method)
    try:
        with urllib.request.urlopen(r, timeout=tmo) as f: return f.status, f.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()[:500]

def scrub(b, lyr):
    s = b.decode('utf8', 'replace') if isinstance(b, bytes) else str(b)
    for x in (TOK, lyr[:20] if lyr else ''):
        if x: s = s.replace(x, '***')
    return s

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--lyrics', required=True); ap.add_argument('--out', required=True)
    ap.add_argument('--model', default='minimax/music-2.5'); ap.add_argument('--dur', type=int, default=0)
    ap.add_argument('--prompt', default=''); ap.add_argument('--resume', default=''); a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    if not TOK: sys.exit('нет REPLICATE_API_TOKEN')
    if a.model not in ('minimax/music-2.5', 'minimax/music-1.5'): sys.exit('модель не из списка')
    lyr = open(a.lyrics, encoding='utf8').read().strip()
    if a.model.endswith('2.5'):
        inp = {'lyrics': lyr[:3500], 'prompt': (a.prompt or STYLE) + (', about %d seconds' % a.dur if a.dur else ''),
               'sample_rate': 44100, 'bitrate': 256000, 'audio_format': 'mp3'}
    else:
        inp = {'lyrics': lyr[:600], 'prompt': (a.prompt or STYLE15)[:300], 'sample_rate': 44100, 'bitrate': 256000,
               'format': 'mp3', 'output_format': 'url'}
    print('model', a.model, 'lyrics chars', len(lyr), 'fields', sorted(inp))
    t = time.time()
    if a.resume:
        s, b = call(API + '/predictions/' + a.resume)
        if s != 200: print('resume HTTP', s); sys.exit(1)
        s, b = 200, b
    else:
      s, b = call('%s/models/%s/predictions' % (API, a.model), json.dumps({'input': inp}).encode(),
                {'Content-Type': 'application/json', 'Prefer': 'wait=60'}, 'POST')
    if s not in (200, 201, 202): print('create HTTP', s); sys.exit(1)   # тело не печатаем: в нём может быть текст
    p = json.loads(b); pid = p.get('id')
    while p.get('status') in ('starting', 'processing') and time.time() - t < 900:
        time.sleep(5)
        s, b = call(API + '/predictions/' + pid)
        if s != 200: print('poll HTTP', s); continue
        p = json.loads(b)
    print('status', p.get('status'), 'sec', round(time.time() - t), 'id', pid)
    m = p.get('metrics') or {}
    print('metrics', json.dumps(m), '| error:', scrub(p.get('error') or '', lyr)[:200])
    json.dump({'status': p.get('status'), 'metrics': m, 'model': a.model, 'id': pid, 'wall_sec': round(time.time() - t)},
              open(a.out + '/replicate.json', 'w'))
    if p.get('status') != 'succeeded': sys.exit(1)
    o = p.get('output'); url = o if isinstance(o, str) else (o[0] if o else '')
    if not url.startswith('http'): print('output не URL (тип %s)' % type(o).__name__); sys.exit(1)
    s, b = call(url, tmo=300)
    print('download HTTP', s, 'bytes', len(b))
    if s != 200: sys.exit(1)
    open(a.out + '/song.mp3', 'wb').write(b)
    # цена: метрики Replicate не дают долларов; печатаем оценку (WaveSpeed $0.075/песня; Replicate см. страницу модели)
    print('price note: Replicate не отдаёт цену в API; оценка $0.05-0.15 за песню (проверить в биллинге)')

if __name__ == '__main__': main()
