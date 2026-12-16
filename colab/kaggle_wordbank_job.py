"""Kaggle: банк русских слов и слогов голосом Vosk TTS ru (f2, Apache-2.0). Слова — tools/wordbank/words_ru.txt (6000 частых),
слоги — syl_ru.txt (запасной вариант для слов вне банка). Выход: один длинный wav (слова через 0,35 с тишины) + bank.json с отрезками."""
import os, sys, subprocess, json, time
WORK = '/kaggle/working'; T0 = time.time()
RAW = 'https://raw.githubusercontent.com/houlashdw/track-studio/main/tools/wordbank/'


def sh(c, check=False):
    print('$', c[:200], flush=True); return subprocess.run(c, shell=True, check=check).returncode


V = '/tmp/venv'; PY = V + '/bin/python'
sh(f'{sys.executable} -m pip install -q uv && {sys.executable} -m uv venv {V} --python 3.11 -q')
sh(f'{sys.executable} -m uv pip install -q --python {PY} torch==2.4.0 soundfile numpy vosk-tts tokenizers transformers')
sh(f'wget -q -O /tmp/words.txt {RAW}words_ru.txt && wget -q -O /tmp/syl.txt {RAW}syl_ru.txt && wc -l /tmp/words.txt /tmp/syl.txt')
CODE = r'''
import json, numpy as np, soundfile as sf, time, sys
from vosk_tts import Model, Synth
SPK = int(sys.argv[1])
m = None
for n in ["vosk-model-tts-ru-0.9-multi", "vosk-model-tts-ru-0.10-multi", "vosk-model-tts-ru-0.8-multi"]:
    try: m = Model(model_name=n); print("model", n); break
    except BaseException as e: print("no", n, e)
s = Synth(m)
W = [("w", x.strip()) for x in open("/tmp/words.txt") if x.strip()] + [("s", x.strip()) for x in open("/tmp/syl.txt") if x.strip()]
out = []; idx = []; pos = 0; sr = None; t0 = time.time(); gap = None
for i, (k, t) in enumerate(W):
    try:
        s.synth(t, "/tmp/w.wav", speaker_id=SPK); y, sr = sf.read("/tmp/w.wav", dtype="float32")
    except BaseException as e:
        print("fail", t, e); continue
    if y.ndim > 1: y = y.mean(1)
    if gap is None: gap = np.zeros(int(.35 * sr), np.float32)
    idx.append(dict(k=k, t=t, a=pos, n=len(y))); out += [y, gap]; pos += len(y) + len(gap)
    if i % 500 == 0: print(i, len(W), round(time.time() - t0), flush=True)
sf.write("/kaggle/working/bank_f%d.wav" % (SPK + 1), np.concatenate(out), sr)
json.dump(dict(sr=sr, spk=SPK, items=idx), open("/kaggle/working/bank_f%d.json" % (SPK + 1), "w"), ensure_ascii=False)
print("ok", len(idx), round(time.time() - t0))
'''
open('/tmp/job_wb.py', 'w').write(CODE)
r = sh(f'cd /tmp && {PY} /tmp/job_wb.py 1 2>&1 | grep -v "B/s" | tail -40 | tee {WORK}/wb.log')
json.dump(dict(rc=r, sec=round(time.time() - T0)), open(WORK + '/done.json', 'w')); print('всего', r)
