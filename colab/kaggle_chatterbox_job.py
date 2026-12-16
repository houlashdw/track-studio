"""Kaggle (GPU T4): озвучка строк Chatterbox Multilingual (MIT, ru) с референсом голоса P2 (сгенерированный, не реальный человек).
Задание: зашифрованный архив (job.json {lines:[{id,text,lang?}], noref?, variants:[{seed,ex,cfg}]} + ref.mp3) по ссылке JOB_URL, пароль JOB_PASS.
Водяной знак Resemble PerTh встроен в модель и НЕ вырезается. Выход в /kaggle/working: <id>_v<k>.wav, done.json"""
import os, sys, subprocess, json, time

WORK = '/kaggle/working'; T0 = time.time(); V = '/tmp/cb'


def sh(c, check=True):
    print('$', c[:200], flush=True); return subprocess.run(c, shell=True, check=check).returncode


sh('nvidia-smi --query-gpu=name,memory.total --format=csv || true')
sh(f'wget -q -O /tmp/job.enc "{os.environ["JOB_URL"]}"')
sh('openssl enc -d -aes-256-cbc -pbkdf2 -iter 200000 -in /tmp/job.enc -out /tmp/job.tgz -pass env:JOB_PASS && mkdir -p /tmp/job && tar -xzf /tmp/job.tgz -C /tmp/job')
sh('ffmpeg -v error -y -i /tmp/job/ref.mp3 -ac 1 -ar 24000 /tmp/job/ref.wav')
sh(f'{sys.executable} -m pip install -q uv')
sh(f'{sys.executable} -m uv venv {V} --python 3.11 -q')
PIP = f'{sys.executable} -m uv pip install -q --python {V}/bin/python'
sh(f'{PIP} chatterbox-tts soundfile')
sh(f'{PIP} "setuptools<81" wheel')   # resemble-perth импортирует pkg_resources: без него PerthImplicitWatermarker = None и модель не создаётся
if sh(f'{V}/bin/python -c "import perth; assert perth.PerthImplicitWatermarker is not None; print(\'perth ok\')"', check=False):
    sh(f'{PIP} --reinstall "setuptools<81" resemble-perth', check=False)
    sh(f'{V}/bin/python -c "import perth; print(perth.PerthImplicitWatermarker)"', check=False)
stress = {}
for name, cmd in (('russian_text_stresser', f'{PIP} russian-text-stresser'),
                  ('russian_text_stresser_git', f'{PIP} git+https://github.com/Desklop/RussianTextStresser'),
                  ('ruaccent', f'{PIP} ruaccent')):
    if os.environ.get('NOSTRESS'): break
    stress[name] = sh(cmd, check=False)
    if name.startswith('russian_text_stresser') and stress[name] == 0: break
    if name == 'ruaccent': break
print('стресс-пакеты', stress, 'установка %.0f с' % (time.time() - T0), flush=True)

RUN = r'''
import os, sys, json, time, re, traceback
import torch, torchaudio as ta, numpy as np
out = sys.argv[1]; J = json.load(open('/tmp/job/job.json'))
try:
    import russian_text_stresser.text_stresser; own = False; print('stresser: пакет есть (стресс ставит токенайзер)')
except Exception as e:
    own = True; print('stresser: нет пакета (%s) — ruaccent' % str(e)[:80])
acc = None
if own:
    try:
        from ruaccent import RUAccent
        acc = RUAccent(); acc.load(omograph_model_size='turbo3.1', use_dictionary=True)
    except Exception as e: print('ruaccent не вышел', str(e)[:200]); acc = None
def prep(t):
    if acc is None: return t
    try:
        y = acc.process_all(t); return re.sub(r'\+([аеёиоуыэюяАЕЁИОУЫЭЮЯ])', lambda m: m.group(1) + '́', y)
    except Exception as e: print('ruaccent строка', str(e)[:100]); return t
from chatterbox.mtl_tts import ChatterboxMultilingualTTS
m = ChatterboxMultilingualTTS.from_pretrained(device='cuda'); print('модель загружена, sr', m.sr, flush=True)
res = []
for it in J['lines']:
    lg = it.get('lang', 'ru'); txt = prep(it['text']) if lg == 'ru' else it['text']
    for k, v in enumerate(J['variants']):
        t = time.time()
        try:
            torch.manual_seed(v['seed']); np.random.seed(v['seed'])
            w = m.generate(txt, language_id=lg, audio_prompt_path=(None if J.get('noref') else '/tmp/job/ref.wav'), exaggeration=v['ex'], cfg_weight=v['cfg'], temperature=v.get('temp', .8))
            ta.save('%s/%s_v%d.wav' % (out, it['id'], k), w.cpu(), m.sr); res.append(dict(id=it['id'], k=k, ok=True, sec=round(time.time() - t, 1), dur=round(w.shape[-1] / m.sr, 2)))
        except Exception as e:
            traceback.print_exc(); res.append(dict(id=it['id'], k=k, ok=False, err=str(e)[:200]))
    print(it['id'], [r.get('dur') for r in res if r['id'] == it['id']], flush=True)
json.dump(dict(res=res, own_stress=own, stress_ok=(acc is not None) or not own), open(out + '/done.json', 'w'))
'''
open(f'{V}/run_job.py', 'w').write(RUN)
sh(f'cd {V} && {V}/bin/python run_job.py {WORK}', check=False)
print('всего %.0f с' % (time.time() - T0), flush=True)
