#!/usr/bin/env python3
"""Один тест ElevenLabs Music (music_v2) -> русский вокал + stem-separation (2 стема).
Ключ только из ELEVENLABS_API_KEY; текст (/tmp/lyr.txt) в логи не печатается.
python3 tools/eleven/music_test.py --lyrics /tmp/lyr.txt --out /tmp/el [--dur 30000] [--min-credits 3000]"""
import os, sys, json, argparse, io, zipfile, urllib.request, urllib.error, uuid, time
API = 'https://api.elevenlabs.io'
KEY = os.environ.get('ELEVENLABS_API_KEY', '')
STYLE = ['dark phonk trap', '142 bpm', 'A# minor', 'heavy 808 bass', 'aggressive male rap vocal in Russian',
         'sung melodic rap', 'Russian language vocals', 'hard hi-hats']
NEG = ['instrumental only', 'English lyrics', 'female vocal']

def req(path, data=None, headers=None, method=None):
    h = {'xi-api-key': KEY}; h.update(headers or {})
    r = urllib.request.Request(API + path, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(r, timeout=600) as f:
            return f.status, dict(f.headers), f.read()
    except urllib.error.HTTPError as e:
        b = e.read()[:400].decode('utf8', 'replace')
        for s in (KEY,):
            if s: b = b.replace(s, '***')
        return e.code, dict(e.headers), b.encode()

def credits():
    s, _, b = req('/v1/user/subscription')
    if s != 200: print('subscription HTTP', s, b[:200]); return None
    j = json.loads(b)
    return j.get('character_limit', 0) - j.get('character_count', 0), j.get('tier')

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--lyrics', required=True); ap.add_argument('--out', required=True)
    ap.add_argument('--dur', type=int, default=30000); ap.add_argument('--min-credits', type=int, default=3000)
    ap.add_argument('--model', default='music_v2'); a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    if not KEY: sys.exit('нет ключа')
    c0 = credits(); print('credits before:', c0)
    if not c0 or c0[0] < a.min_credits: sys.exit('мало кредитов, стоп')
    lyr = open(a.lyrics, encoding='utf8').read().strip()
    plan = {'chunks': [{'text': '[Verse]\n' + lyr, 'duration_ms': a.dur, 'positive_styles': STYLE, 'negative_styles': NEG}]}
    body = json.dumps({'composition_plan': plan, 'model_id': a.model}).encode()
    t = time.time()
    s, h, b = req('/v1/music?output_format=mp3_44100_128', body, {'Content-Type': 'application/json'}, 'POST')
    print('compose HTTP', s, 'bytes', len(b), 'sec', round(time.time() - t))
    if s != 200:
        print(b[:300].decode('utf8', 'replace').replace(lyr[:20], '***')); sys.exit(1)
    open(a.out + '/music_full.mp3', 'wb').write(b)
    print('song-id header:', {k: v for k, v in h.items() if 'id' in k.lower()})
    c1 = credits(); print('credits after compose:', c1)
    # stems
    bd = uuid.uuid4().hex
    parts = [('stem_variation_id', None, 'two_stems_v1'), ('file', 'music_full.mp3', b)]
    out = b''
    for n, fn, v in parts:
        out += ('--%s\r\nContent-Disposition: form-data; name="%s"' % (bd, n)).encode()
        if fn: out += ('; filename="%s"\r\nContent-Type: audio/mpeg' % fn).encode()
        out += b'\r\n\r\n' + (v if isinstance(v, bytes) else v.encode()) + b'\r\n'
    out += ('--%s--\r\n' % bd).encode()
    s, h, z = req('/v1/music/stem-separation?output_format=mp3_44100_128', out, {'Content-Type': 'multipart/form-data; boundary=' + bd}, 'POST')
    print('stems HTTP', s, 'bytes', len(z))
    if s == 200:
        try:
            zf = zipfile.ZipFile(io.BytesIO(z)); print('zip:', zf.namelist())
            for n in zf.namelist():
                open(a.out + '/stem_' + os.path.basename(n).replace(' ', '_'), 'wb').write(zf.read(n))
        except Exception as e:
            print('zip error', e); open(a.out + '/stems.bin', 'wb').write(z)
    else: print(z[:300].decode('utf8', 'replace'))
    c2 = credits(); print('credits after stems:', c2)
    json.dump({'before': c0, 'after_compose': c1, 'after_stems': c2, 'dur_ms': a.dur}, open(a.out + '/credits.json', 'w'))

if __name__ == '__main__': main()
