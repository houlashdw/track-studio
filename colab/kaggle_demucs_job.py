"""Kaggle GPU: отделить вокал (Demucs htdemucs, MIT) у всех flac из задания. Выход: <имя>_voc.wav (моно 32 кГц), done.json."""
import os, subprocess, json, glob, time
W = '/kaggle/working'; T0 = time.time()
def sh(c): print('$', c[:200], flush=True); return subprocess.run(c, shell=True).returncode
sh(f'wget -q -O /tmp/job.enc "{os.environ["JOB_URL"]}"')
sh('openssl enc -d -aes-256-cbc -pbkdf2 -iter 200000 -in /tmp/job.enc -out /tmp/job.tgz -pass env:JOB_PASS && mkdir -p /tmp/job && tar -xzf /tmp/job.tgz -C /tmp/job && ls -la /tmp/job')
sh('pip install -q demucs soundfile')
res = {}
for f in sorted(glob.glob('/tmp/job/*.flac')):
    b = os.path.basename(f)[:-5]
    r = sh(f'python -m demucs --two-stems=vocals -n htdemucs -d cuda -o /tmp/sep "{f}"')
    v = f'/tmp/sep/htdemucs/{b}/vocals.wav'
    if os.path.exists(v): sh(f'ffmpeg -v error -y -i "{v}" -ac 1 -ar 32000 "{W}/{b}_voc.wav"')
    res[b] = r
json.dump(dict(res=res, sec=round(time.time() - T0)), open(W + '/done.json', 'w')); print(res)
