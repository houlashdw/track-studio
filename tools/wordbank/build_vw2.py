"""Добавить большой банк (wbbig: bank_w*.json, Ogg Opus base64) в app/lib/vw: обрезка тишины, громкость, признаки → <id>.ogg (Ogg Opus через libsndfile), дописать index.json.
python3 tools/wordbank/build_vw2.py app/lib/vw /tmp/wbo/bank_w1.json ..."""
import sys, os, io, json, base64, subprocess, tempfile
import numpy as np, soundfile as sf
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_vw import trim, feats


def main(out, *parts):
    I = json.load(open(out + '/index.json')); W = I['w']; n0 = 0x10000; items = []
    for p in parts:
        for it in json.load(open(p))['items']:
            if it['t'] not in W: items.append(it)
    def enc(a):
        k, it = a; fid = '%05x' % (n0 + k); dst = '%s/%s.ogg' % (out, fid)
        try:
            y, sr = sf.read(io.BytesIO(base64.b64decode(it['b'])), dtype='float32'); y = trim(y, sr)
            if len(y) < .05 * sr: return None
            y = (y / max(1e-4, np.abs(y).max()) * .89).astype(np.float32); on, f0 = feats(y.astype(np.float64), sr)
            sf.write(dst, y, sr, format='OGG', subtype='OPUS', compression_level=.95)
            return it['t'], [fid, round(len(y) / sr, 3), on, f0]
        except Exception as e: print('fail', it['t'], e); return None
    add = 0
    with ThreadPoolExecutor(4) as ex:
        for r in ex.map(enc, enumerate(items)):
            if r: W[r[0]] = r[1]; add += 1
    I['v'] = 2; json.dump(I, open(out + '/index.json', 'w'), ensure_ascii=False, separators=(',', ':'))
    print('добавлено', add, 'всего слов', len(W))


if __name__ == '__main__': main(*sys.argv[1:])
