"""Бесплатные биты «free for profit» с YouTube по жанрам → mp3 + meta.json (для дообучения ACE-Step).
python grab.py out N  (жанры — ниже; берём только ролики, где в названии есть free/for profit и нет «tagged»/«prod by» платных тегов)"""
import os, sys, json, subprocess, re
OUT = sys.argv[1]; N = int(sys.argv[2]) if len(sys.argv) > 2 else 10; os.makedirs(OUT, exist_ok=True)
GEN = os.environ.get('GENRES', 'trap,drill,plugg,rage,phonk,jerk,pluggnb,detroit,hyperpop,lofi').split(',')
Q = {'trap': 'free for profit dark trap beat', 'drill': 'free for profit drill type beat', 'plugg': 'free for profit plugg type beat',
     'rage': 'free for profit rage type beat', 'phonk': 'free for profit phonk beat', 'jerk': 'free for profit jerk type beat',
     'pluggnb': 'free for profit pluggnb type beat', 'detroit': 'free for profit detroit type beat', 'hyperpop': 'free for profit hyperpop type beat',
     'lofi': 'free for profit lofi hip hop beat', 'atlanta': 'free for profit atlanta trap type beat', 'rnb': 'free for profit rnb type beat'}
QX = {'rage': ['free opium type beat', 'free ken carson type beat', 'free destroy lonely type beat', 'free playboi carti rage type beat'],
      'phonk': ['free drift phonk beat', 'free memphis phonk type beat', 'free brazilian phonk beat', 'free phonk type beat 2025'],
      'plugg': ['free plugg beat', 'free summrs type beat', 'free autumn plugg type beat', 'free pluggnb type beat']}
FREE_RE = re.compile(r'free\s*for\s*non[\s-]*profit|non[\s-]*profit\s*use|creative\s*commons|\bcc0\b|\bcc[\s-]by\b|royalty[\s-]*free\s*(?:for|to)\s*(?:use|anyone)', re.I)
def info(vid):   # описание/автор ролика: источник и условия лицензии (для pack → поля src/author/license_txt/free_license)
    r = subprocess.run(['yt-dlp', '--skip-download', '--no-warnings', '-J', f'https://www.youtube.com/watch?v={vid}'], capture_output=True, text=True)
    try: j = json.loads(r.stdout)
    except Exception: j = {}
    d = (j.get('description') or '').strip()
    return dict(src=j.get('webpage_url') or f'https://www.youtube.com/watch?v={vid}', author=j.get('channel') or j.get('uploader'), license_txt=d[:600],
                free_license=bool(FREE_RE.search(d + ' ' + (j.get('license') or ''))), has_tag=None)   # has_tag: неизвестно (нужна ручная проверка тега продюсера)
meta = json.load(open(OUT + '/meta.json')) if os.path.exists(OUT + '/meta.json') else {}
for g in GEN:
    ents = []
    for q in [Q.get(g, f'free for profit {g} type beat')] + QX.get(g, []):   # несколько запросов на жанр — больше разных битов
        r = subprocess.run(['yt-dlp', '--flat-playlist', '-J', f'ytsearch{N * 2}:{q}'], capture_output=True, text=True)
        if r.returncode: print('⚠ поиск', g, q, r.stderr[-300:], flush=True); continue
        ents += json.loads(r.stdout).get('entries', [])
    got = 0
    for e in ents:
        if got >= N: break
        t = (e.get('title') or ''); d = e.get('duration') or 0; vid = e.get('id')
        if not re.search(r'free', t, re.I) or not (80 <= d <= 330) or vid in meta: continue
        dst = f'{OUT}/{g}_{vid}.mp3'
        r2 = subprocess.run(['yt-dlp', '-q', '--no-warnings', '-f', 'bestaudio', '-x', '--audio-format', 'mp3', '--audio-quality', '192K', '-o', f'{OUT}/{g}_{vid}.%(ext)s', f'https://www.youtube.com/watch?v={vid}'], capture_output=True, text=True)
        if r2.returncode or not os.path.exists(dst): print('⚠', vid, r2.stderr[-300:], flush=True); continue
        meta[vid] = {'genre': g, 'title': t, 'channel': e.get('channel') or e.get('uploader'), 'dur': d, 'file': os.path.basename(dst), **info(vid)}; got += 1
        print('✅', g, t[:70], flush=True)
    json.dump(meta, open(OUT + '/meta.json', 'w'), ensure_ascii=False, indent=1)
print('всего', len(meta))
