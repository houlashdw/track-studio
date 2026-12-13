"""Kaggle (бесплатный GPU): проба осуществимости DiffRhythm (≤8 ГБ) и YuE (s1 7B, 4 бита) для рэп-вокала на английском тексте.
Задание: зашифрованный архив (lyr.txt) по JOB_URL, пароль JOB_PASS. Выход в /kaggle/working: diffrhythm_clip.mp3, probe.json, probe.log"""
import os, sys, subprocess, json, time, re, glob, traceback

WORK = '/kaggle/working'; T0 = time.time(); P = {'t0': time.strftime('%H:%M:%S')}
os.environ.setdefault('HF_HOME', '/tmp/hf')


def sh(c, check=False, cwd=None, tail=1200):
    print('$', c[:200], flush=True)
    r = subprocess.run(c, shell=True, cwd=cwd, capture_output=True, text=True)
    out = (r.stdout or '') + (r.stderr or '')
    print(out[-tail:], flush=True)
    return r.returncode, out


def save():
    json.dump(P, open(WORK + '/probe.json', 'w'), ensure_ascii=False, indent=1, default=str)


sh('nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv; df -h /tmp /kaggle/working | tail -2; free -g | head -2; python --version')
P['gpu'] = sh('nvidia-smi --query-gpu=name,memory.total --format=csv,noheader')[1].strip()
sh('wget -q -O /tmp/job.enc "%s"' % os.environ['JOB_URL'])
sh('openssl enc -d -aes-256-cbc -pbkdf2 -iter 200000 -in /tmp/job.enc -out /tmp/job.tgz -pass env:JOB_PASS && mkdir -p /tmp/job && tar -xzf /tmp/job.tgz -C /tmp/job')
LYR = open('/tmp/job/lyr.txt').read()
verse = [l.strip() for l in LYR.split('[Chorus]')[0].replace('[Verse]', '').strip().splitlines() if l.strip()]
chor = [l.strip() for l in (LYR.split('[Chorus]')[1] if '[Chorus]' in LYR else '').strip().splitlines() if l.strip()]


def lrc():
    t = 6.0; o = []
    for l in verse: o.append('[%02d:%05.2f]%s' % (int(t // 60), t % 60, l)); t += 4.0
    t += 1.0
    for l in chor: o.append('[%02d:%05.2f]%s' % (int(t // 60), t % 60, l)); t += 2.5
    return '\n'.join(o) + '\n'


# ---------- DiffRhythm ----------
def diffrhythm():
    t = time.time(); D = '/tmp/DR'; r = {}
    sh('apt-get -qq install -y espeak-ng >/dev/null 2>&1 || true')
    sh('git clone -q --depth 1 https://github.com/ASLP-lab/DiffRhythm.git %s' % D)
    lic = sh('head -c 300 LICENSE; grep -i license README.md | head -5', cwd=D)[1]; r['license_head'] = lic[:400]
    sh('cat requirements.txt | head -50', cwd=D)
    rc, out = sh('%s -m pip install -q -r requirements.txt 2>&1 | tail -15' % sys.executable, cwd=D, tail=2500)
    open(D + '/q.lrc', 'w').write(lrc())
    sh('%s infer/infer.py --help 2>&1 | head -40' % sys.executable, cwd=D, tail=2500)
    mem_t = time.time()
    cmd = ('PYTHONPATH=%s PHONEMIZER_ESPEAK_LIBRARY=/usr/lib/x86_64-linux-gnu/libespeak-ng.so.1 %s infer/infer.py --lrc-path q.lrc '
           '--ref-prompt "female rapper, trap rap, hip hop, dark, aggressive, 808 bass, tight rhythmic flow, dry female vocal" '
           '--audio-length 95 --repo_id ASLP-lab/DiffRhythm-base --output-dir /tmp/dr_out --chunked') % (D, sys.executable)
    rc, out = sh(cmd, cwd=D, tail=3000); r['infer_rc'] = rc; r['infer_s'] = round(time.time() - mem_t)
    r['peak_mb'] = sh('nvidia-smi --query-gpu=memory.used --format=csv,noheader')[1].strip()
    wavs = glob.glob('/tmp/dr_out/**/*.wav', recursive=True) + glob.glob('/tmp/dr_out/**/*.mp3', recursive=True) + glob.glob('/tmp/dr_out/**/*.flac', recursive=True)
    r['outputs'] = wavs
    if wavs:
        sh('ffmpeg -v error -y -i "%s" -t 40 -b:a 192k %s/diffrhythm_clip.mp3' % (wavs[0], WORK)); r['ok'] = True
    r['total_s'] = round(time.time() - t); return r


# ---------- YuE: замер скорости декодирования s1 в 4 битах ----------
def yue():
    t = time.time(); r = {}
    sh('%s -m pip install -q -U bitsandbytes accelerate transformers huggingface_hub 2>&1 | tail -3' % sys.executable)
    from huggingface_hub import hf_hub_download
    for rid in ('m-a-p/YuE-s1-7B-anneal-en-cot', 'm-a-p/YuE-s2-1B-general', 'HKUSTAudio/YuE-s2-1B-general'):
        try:
            f = hf_hub_download(rid, 'README.md'); tx = open(f, errors='replace').read()
            m = re.search(r'^license:\s*(\S+)', tx, re.M); r['license_' + rid] = m.group(1) if m else '?'
        except Exception as e: r['license_' + rid] = 'err ' + str(e)[:80]
    import torch
    from transformers import AutoModelForCausalLM, BitsAndBytesConfig
    q = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_compute_dtype=torch.float16, bnb_4bit_quant_type='nf4')
    t1 = time.time()
    m = AutoModelForCausalLM.from_pretrained('m-a-p/YuE-s1-7B-anneal-en-cot', quantization_config=q, device_map='auto', attn_implementation='sdpa', torch_dtype=torch.float16, low_cpu_mem_usage=True)
    r['load_s'] = round(time.time() - t1); r['mem_gb_after_load'] = round(torch.cuda.memory_allocated() / 1e9, 2)
    V = m.config.vocab_size; B = 2; L = 700
    ids = torch.randint(100, V - 100, (B, L), device='cuda:0')
    with torch.no_grad():
        m.generate(ids, max_new_tokens=8, min_new_tokens=8, do_sample=False)   # прогрев
        for n in (128, 384):
            torch.cuda.synchronize(); t2 = time.time()
            m.generate(ids, max_new_tokens=n, min_new_tokens=n, do_sample=True, top_p=.93, temperature=1.0)
            torch.cuda.synchronize(); dt = time.time() - t2; r['tok_s_batch%d_n%d' % (B, n)] = round(n / dt, 2)
    r['peak_gb'] = round(torch.cuda.max_memory_allocated() / 1e9, 2)
    ts = r['tok_s_batch%d_n384' % B]
    r['est_stage1_30s_min'] = round(3000 / ts / 60, 1)   # 3000 токенов ≈ 30 с (по README YuE), батч 2 = условный + безусловный проход для guidance
    r['est_total_30s_min_with_s2'] = round(3000 / ts / 60 * 1.25, 1)
    r['total_s'] = round(time.time() - t); return r


for name, fn in (('diffrhythm', diffrhythm), ('yue', yue)):
    try: P[name] = fn()
    except Exception as e: traceback.print_exc(); P[name] = {'error': str(e)[:400]}
    P['elapsed_s'] = round(time.time() - T0); save()
print(json.dumps(P, ensure_ascii=False, indent=1, default=str)[:4000], flush=True)
