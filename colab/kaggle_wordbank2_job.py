"""Kaggle: дополнительный банк слов Vosk TTS ru f2 (Apache-2.0). Слова — /tmp/job/words.txt из задания.
Выход: bank_part.json {sr:24000, items:[{t, b}]} — каждое слово отдельным Ogg Opus 24 кГц 20 кбит/с (base64), чтобы влезло в git."""
import os, sys, subprocess, json, time
WORK = '/kaggle/working'; T0 = time.time()
def sh(c): print('$', c[:200], flush=True); return subprocess.run(c, shell=True).returncode
sh(f'wget -q -O /tmp/job.enc "{os.environ["JOB_URL"]}"')
sh('openssl enc -d -aes-256-cbc -pbkdf2 -iter 200000 -in /tmp/job.enc -out /tmp/job.tgz -pass env:JOB_PASS && mkdir -p /tmp/job && tar -xzf /tmp/job.tgz -C /tmp/job && wc -l /tmp/job/words.txt')
V = '/tmp/venv'; PY = V + '/bin/python'
sh(f'{sys.executable} -m pip install -q uv && {sys.executable} -m uv venv {V} --python 3.11 -q')
sh(f'{sys.executable} -m uv pip install -q --python {PY} torch==2.4.0 soundfile numpy vosk-tts tokenizers transformers')
CODE = r'''
import json, numpy as np, soundfile as sf, time, subprocess, base64, sys
from vosk_tts import Model, Synth
m = None
for n in ["vosk-model-tts-ru-0.9-multi", "vosk-model-tts-ru-0.10-multi"]:
    try: m = Model(model_name=n); print("model", n); break
    except BaseException as e: print("no", n, e)
s = Synth(m); W = [x.strip() for x in open("/tmp/job/words.txt") if x.strip()]; out = []; t0 = time.time()
for i, t in enumerate(W):
    if time.time() - t0 > 70 * 60: print("time limit at", i); break
    try: s.synth(t, "/tmp/w.wav", speaker_id=1)
    except BaseException as e: print("fail", t, e); continue
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", "/tmp/w.wav", "-ac", "1", "-ar", "24000", "-c:a", "libopus", "-b:a", "20k", "-f", "ogg", "/tmp/w.ogg"])
    if r.returncode: continue
    out.append(dict(t=t, b=base64.b64encode(open("/tmp/w.ogg", "rb").read()).decode()))
    if i % 500 == 0: print(i, len(W), round(time.time() - t0), flush=True)
json.dump(dict(sr=24000, items=out), open("/kaggle/working/bank_part.json", "w"), ensure_ascii=False); print("ok", len(out), round(time.time() - t0))
'''
open('/tmp/job_wb2.py', 'w').write(CODE)
r = sh(f'cd /tmp && {PY} /tmp/job_wb2.py 2>&1 | grep -v "B/s" | tail -30 | tee {WORK}/wb.log')
json.dump(dict(rc=r, sec=round(time.time() - T0)), open(WORK + '/done.json', 'w')); print('всего', r)
