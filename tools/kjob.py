#!/usr/bin/env python3
"""Общий запуск задания на бесплатной T4 Kaggle: папка с job.json + файлами -> зашифрованный архив (ветка kjob) -> приватный ноутбук <script> -> вывод.
python3 tools/kjob.py <job_dir> <out_dir> colab/kaggle_seedvc_job.py      (KAGGLE_USERNAME/KAGGLE_KEY, PUSH_URL в окружении)"""
import os, sys, json, time, subprocess, tempfile, secrets, glob, shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); KU = os.environ['KAGGLE_USERNAME']; REPO = 'houlashdw/track-studio'
def run(c, **kw): return subprocess.run(c, shell=isinstance(c, str), check=True, text=True, capture_output=True, **kw).stdout


def main(jd, out, script):
    os.makedirs(out, exist_ok=True); t0 = time.time(); d = tempfile.mkdtemp(); slug = 'tsj-' + secrets.token_hex(3); KREF = KU + '/' + slug
    run(['tar', '-czf', d + '/job.tgz', '-C', jd] + sorted(os.listdir(jd))); P = secrets.token_hex(24)
    run(['openssl', 'enc', '-aes-256-cbc', '-pbkdf2', '-iter', '200000', '-salt', '-in', d + '/job.tgz', '-out', d + '/job.enc', '-pass', 'pass:' + P])
    g = d + '/git'; os.makedirs(g); shutil.copy(d + '/job.enc', g)
    run('git init -q -b kjob && git config user.name gha && git config user.email gha@users.noreply.github.com && git add -A && git commit -q -m job', cwd=g)
    run(['git', 'push', '-q', '-f', os.environ['PUSH_URL'], 'kjob'], cwd=g); sha = run('git rev-parse HEAD', cwd=g).strip()
    k = d + '/k'; os.makedirs(k)
    open(k + '/main.py', 'w').write('import os; os.environ.update(JOB_URL=%r, JOB_PASS=%r)\n' % (f'https://raw.githubusercontent.com/{REPO}/{sha}/job.enc', P) + open(os.path.join(ROOT, script)).read())
    json.dump({'id': KREF, 'title': slug, 'code_file': 'main.py', 'language': 'python', 'kernel_type': 'script', 'is_private': True, 'enable_gpu': True, 'enable_internet': True,
               'dataset_sources': [], 'competition_sources': [], 'kernel_sources': []}, open(k + '/kernel-metadata.json', 'w'))
    print(run(['kaggle', 'kernels', 'push', '-p', k])[-300:], flush=True); time.sleep(30)
    while time.time() - t0 < float(os.environ.get('KJOB_MAX_MIN', '85')) * 60:
        try: st = run(['kaggle', 'kernels', 'status', KREF]).strip().splitlines()[-1]
        except subprocess.CalledProcessError as e: st = 'status? ' + (e.stdout or '')[-100:]
        print('%4.0f с  %s' % (time.time() - t0, st), flush=True)
        if any(x in st.lower() for x in ('complete', 'error', 'cancel')): break
        time.sleep(20)
    o = d + '/out'; os.makedirs(o); subprocess.run(['kaggle', 'kernels', 'output', KREF, '-p', o], capture_output=True, text=True); n = 0
    for f in glob.glob(o + '/*'):
        if f.endswith('.wav'): subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', f, '-c:a', 'flac', out + '/' + os.path.basename(f)[:-4] + '.flac'], check=True); n += 1
        elif f.endswith(('.json', '.log', '.tgz')): shutil.copy(f, out); n += f.endswith('.tgz')
    for lg in glob.glob(out + '/*.log'): print(open(lg, errors='replace').read()[-2500:], flush=True)
    subprocess.run(['kaggle', 'kernels', 'delete', KREF, '-y'], capture_output=True)
    print('Kaggle: файлов %d за %.0f с' % (n, time.time() - t0), flush=True); return n


if __name__ == '__main__':
    sys.exit(0 if main(*sys.argv[1:4]) else 1)
