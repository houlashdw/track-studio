"""Kaggle (GPU T4): смена тембра вокала (Seed-VC, GPL-3.0, певческая модель с f0) — подача/высота/фразы исходника остаются, тембр = референс.
Задание: зашифрованный архив (job.json {runs:[{src, ref, shift, steps, cfg, name}]} + аудио) по ссылке JOB_URL, пароль JOB_PASS.
Референс — только синтетический голос (не реальный человек). Выход в /kaggle/working: <name>.wav, done.json, *.log"""
import os, sys, subprocess, json, time, glob, shutil

WORK = '/kaggle/working'; T0 = time.time()


def sh(c, check=True):
    print('$', c[:220], flush=True); return subprocess.run(c, shell=True, check=check).returncode


sh('nvidia-smi --query-gpu=name,memory.total --format=csv || true')
sh(f'wget -q -O /tmp/job.enc "{os.environ["JOB_URL"]}"')
sh('openssl enc -d -aes-256-cbc -pbkdf2 -iter 200000 -in /tmp/job.enc -out /tmp/job.tgz -pass env:JOB_PASS && mkdir -p /tmp/job && tar -xzf /tmp/job.tgz -C /tmp/job && ls -la /tmp/job')
sh('git clone -q --depth 1 https://github.com/Plachtaa/seed-vc /tmp/svc')
sh('cd /tmp/svc && git log -1 --format=%H')
sh('cat /tmp/svc/requirements.txt', check=False)
V = '/tmp/venv'; PY = V + '/bin/python'
sh(f'{sys.executable} -m pip install -q uv && {sys.executable} -m uv venv {V} --python 3.10 -q')
UV = f'{sys.executable} -m uv pip install -q --python {PY}'
sh(f'{UV} torch==2.4.0 torchaudio==2.4.0', check=False)
req = [l for l in open('/tmp/svc/requirements.txt').read().splitlines() if l.strip() and not l.lower().startswith(('torch', '--'))]
open('/tmp/req.txt', 'w').write('\n'.join(req)); sh(f'{UV} -r /tmp/req.txt', check=False)
sh(f'cd /tmp/svc && {PY} inference.py --help 2>&1 | tail -40', check=False)
J = json.load(open('/tmp/job/job.json')); res = []
for r in J['runs']:
    t = time.time(); od = '/tmp/o_' + r['name']; os.makedirs(od, exist_ok=True)
    c = (f'cd /tmp/svc && {PY} inference.py --source /tmp/job/{r["src"]} --target /tmp/job/{r["ref"]} --output {od} '
         f'--diffusion-steps {r.get("steps", 30)} --length-adjust 1.0 --inference-cfg-rate {r.get("cfg", .7)} --f0-condition True '
         f'--auto-f0-adjust False --semi-tone-shift {r.get("shift", 0)} --fp16 True')
    rc = sh(c + f' > {WORK}/{r["name"]}.log 2>&1', check=False); sh(f'tail -15 {WORK}/{r["name"]}.log', check=False)
    w = sorted(glob.glob(od + '/*.wav'))
    if w: shutil.copy(w[-1], f'{WORK}/{r["name"]}.wav')
    res.append(dict(name=r['name'], rc=rc, ok=bool(w), sec=round(time.time() - t, 1)))
json.dump(dict(res=res), open(WORK + '/done.json', 'w')); print('всего %.0f с' % (time.time() - T0), res, flush=True)
