"""Kaggle: прослушка русских женских TTS-голосов (kokoro-ru sveta/masha — OpenRAIL; Silero v4_ru xenia/kseniya/baya — CC BY-NC 4.0;
Vosk TTS ru multi — Apache-2.0). Тексты — наши строки. Выход /kaggle/working/<engine>_<voice>_<i>.wav, done.json."""
import os, sys, subprocess, json, time
WORK = '/kaggle/working'; T0 = time.time()
LINES = ['Ночь на проводах, город не спит.', 'Неон по лужам тихо бежит.', 'Я иду сквозь дым и холодный свет.', 'Мне до рассвета дела нет.', 'Сердце бьёт в такт, я держу свой ритм.', 'Тени за спиной, но никто не говорит.', 'Шаг за шагом вверх по бетонным снам.', 'Этот город мой, я его не сдам.', 'Гори, гори, моя звезда!', 'Не отпускай меня никогда.', 'Гори, гори до утра!', 'Это наша ночь, это наша игра.']


def sh(c, check=False):
    print('$', c[:200], flush=True); return subprocess.run(c, shell=True, check=check).returncode


sh('apt-get install -y -q espeak-ng >/dev/null 2>&1 || true')
V = '/tmp/venv'; PY = V + '/bin/python'
sh(f'{sys.executable} -m pip install -q uv && {sys.executable} -m uv venv {V} --python 3.11 -q')
UV = f'{sys.executable} -m uv pip install -q --python {PY}'
sh(f'{UV} torch==2.4.0 torchaudio==2.4.0 soundfile numpy omegaconf huggingface_hub')
res = {}
open('/tmp/lines.json', 'w').write(json.dumps(LINES, ensure_ascii=False))

KOK = r'''
import torch, soundfile as sf, json, sys, os
from huggingface_hub import hf_hub_download
REPO = "zaakirio/kokoro-ru"; import shutil
from huggingface_hub import snapshot_download
d = snapshot_download(REPO, local_dir="/tmp/kk", allow_patterns=["*.py", "espeak-data/*", "*.txt", "*.json", "*.tsv", "data/*"]); sys.path.insert(0, d); print(os.listdir(d))
from kokoro import KModel
from ru_g2p import RuG2P
g2p = RuG2P(); model = KModel(repo_id=REPO, model=hf_hub_download(REPO, "kokoro-ru-v2-base.pth")).eval()
L = json.load(open("/tmp/lines.json"))
for v in ["masha"]:
    pack = torch.load(hf_hub_download(REPO, f"voices/{v}.pt"), map_location="cpu", weights_only=False)
    for i, t in enumerate(L):
        ipa, oov = g2p(t)
        with torch.no_grad(): a = model(ipa, pack[len(ipa) - 1], 1.0, return_output=True).audio
        sf.write(f"/kaggle/working/kokoro_{v}_{i}.wav", a.cpu().numpy(), 24000); print("ok", v, i, oov)
'''
SIL = r'''
import torch, soundfile as sf, json
L = json.load(open("/tmp/lines.json"))
m, _ = torch.hub.load("snakers4/silero-models", "silero_tts", language="ru", speaker="v4_ru", trust_repo=True)
for v in ["baya"]:
    for i, t in enumerate(L):
        a = m.apply_tts(text=t, speaker=v, sample_rate=48000); sf.write(f"/kaggle/working/silero_{v}_{i}.wav", a.numpy(), 48000); print("ok", v, i)
'''
VOS = r'''
import json
from vosk_tts import Model, Synth
L = json.load(open("/tmp/lines.json")); m = None
for n in ["vosk-model-tts-ru-0.9-multi", "vosk-model-tts-ru-0.10-multi", "vosk-model-tts-ru-0.9-multi", "vosk-model-tts-ru-0.8-multi", "vosk-model-tts-ru-0.7-multi"]:
    try: m = Model(model_name=n); print("model", n); break
    except BaseException as e: print("no", n, e)
s = Synth(m)
for k in [1, 2]:
    for i, t in enumerate(L):
        s.synth(t, f"/kaggle/working/vosk_f{k+1}_{i}.wav", speaker_id=k); print("ok", k, i)
'''
for name, code, deps in [('silero', SIL, ''), ('vosk', VOS, 'vosk-tts'), ('kokoro', KOK, 'kokoro ruaccent "torch>=2.6" "torchaudio>=2.6"')]:
    if deps: sh(f'{UV} {deps}')
    open(f'/tmp/job_{name}.py', 'w').write(code)
    res[name] = sh(f'cd /tmp && {PY} /tmp/job_{name}.py 2>&1 | tail -30 | tee {WORK}/{name}.log', check=False)
json.dump(dict(res=res, sec=round(time.time() - T0)), open(WORK + '/done.json', 'w')); print('всего', res)
