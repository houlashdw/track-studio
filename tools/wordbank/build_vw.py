"""Банк слов для приложения: длинный wav с Kaggle (kaggle_wordbank_job.py) → app/lib/vw/<id>.ogg + index.json.
python3 tools/wordbank/build_vw.py bank_f2.wav bank_f2.json app/lib/vw
index.json: {sr, v, w: {слово: [id, длит_с, онсет_озвончения_с, f0_мидл_midi]}, s: {слог: [...]}}. Голос Vosk TTS ru f2 (Apache-2.0)."""
import sys, os, json, subprocess, tempfile
import numpy as np, soundfile as sf, pyworld as pw
from concurrent.futures import ThreadPoolExecutor


def trim(y, sr):
    a = np.abs(y); w = int(.01 * sr); e = np.sqrt(np.convolve(a * a, np.ones(w) / w, 'same')); thr = e.max() * 10 ** (-40 / 20)
    on = np.where(e > thr)[0]
    if not len(on): return y[:0]
    i0, i1 = max(0, on[0] - int(.008 * sr)), min(len(y), on[-1] + int(.03 * sr)); y = y[i0:i1].copy()
    f = min(int(.004 * sr), len(y) // 4); y[:f] *= np.linspace(0, 1, f); f2 = min(int(.02 * sr), len(y) // 3); y[-f2:] *= np.linspace(1, 0, f2)
    return y


def feats(y, sr):
    x = y.astype(np.float64); f0, t = pw.dio(x, sr, f0_floor=80, f0_ceil=600, frame_period=5); f0 = pw.stonemask(x, f0, t, sr)
    v = np.where(f0 > 0)[0]
    if not len(v): return 0.0, 0.0
    return round(v[0] * .005, 3), round(float(69 + 12 * np.log2(np.median(f0[v]) / 440)), 2)


def main(wav, js, out):
    os.makedirs(out, exist_ok=True); X, sr = sf.read(wav, dtype='float32'); J = json.load(open(js)); sr = J['sr']
    W, S = {}, {}; jobs = []
    for k, it in enumerate(J['items']):
        y = trim(X[it['a']:it['a'] + it['n']], sr)
        if len(y) < .05 * sr: continue
        pk = np.abs(y).max(); y = y / pk * .89
        jobs.append((k, it, y))
    def enc(j):
        k, it, y = j; fid = '%04x' % k; on, f0 = feats(y, sr)
        d = tempfile.mkdtemp(); p = d + '/a.wav'; sf.write(p, y, sr)
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', p, '-ac', '1', '-c:a', 'libvorbis', '-q:a', '1', '%s/%s.ogg' % (out, fid)], check=True)
        return it, fid, round(len(y) / sr, 3), on, f0
    with ThreadPoolExecutor(4) as ex:
        for it, fid, du, on, f0 in ex.map(enc, jobs):
            (W if it['k'] == 'w' else S)[it['t']] = [fid, du, on, f0]
    json.dump(dict(sr=sr, v=1, voice='vosk-tts ru 0.9 f2 (Apache-2.0)', w=W, s=S), open(out + '/index.json', 'w'), ensure_ascii=False, separators=(',', ':'))
    tot = sum(os.path.getsize(os.path.join(out, f)) for f in os.listdir(out))
    print('слов', len(W), 'слогов', len(S), 'размер %.1f МБ' % (tot / 1e6))


if __name__ == '__main__': main(*sys.argv[1:4])
