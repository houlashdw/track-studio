"""Озвучка строк Chatterbox Multilingual на бесплатной T4 Kaggle (без Modal и ElevenLabs).
python3 tools/cb_tts.py <lines.json> <out_dir>      lines.json = {"lines":[{"id","text"}], "variants":[{"seed","ex","cfg"}]} (расшифрованный текст, не коммитить)
Окружение: KAGGLE_USERNAME/KAGGLE_KEY, PUSH_URL. Выход: <out_dir>/<id>_v<k>.mp3 (320k; водяной знак PerTh остаётся), done.json, kaggle.log"""
import os, sys, json, time, subprocess, tempfile, secrets, glob, shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); KU = os.environ['KAGGLE_USERNAME']; REPO = 'houlashdw/track-studio'
def run(c, **kw): return subprocess.run(c, shell=isinstance(c, str), check=True, text=True, capture_output=True, **kw).stdout


def main(jf, out):
    os.makedirs(out, exist_ok=True); t0 = time.time(); d = tempfile.mkdtemp(); slug = 'tsc-' + secrets.token_hex(3); KREF = KU + '/' + slug
    shutil.copy(jf, d + '/job.json'); shutil.copy(os.path.join(ROOT, 'tools', 'eleven', 'p2_ref.mp3'), d + '/ref.mp3')
    run(['tar', '-czf', d + '/job.tgz', '-C', d, 'job.json', 'ref.mp3']); P = secrets.token_hex(24)
    run(['openssl', 'enc', '-aes-256-cbc', '-pbkdf2', '-iter', '200000', '-salt', '-in', d + '/job.tgz', '-out', d + '/job.enc', '-pass', 'pass:' + P])
    g = d + '/git'; os.makedirs(g); shutil.copy(d + '/job.enc', g)
    run('git init -q -b kjob && git config user.name gha && git config user.email gha@users.noreply.github.com && git add -A && git commit -q -m job', cwd=g)
    run(['git', 'push', '-q', '-f', os.environ['PUSH_URL'], 'kjob'], cwd=g); sha = run('git rev-parse HEAD', cwd=g).strip()
    k = d + '/k'; os.makedirs(k)
    open(k + '/main.py', 'w').write('import os; os.environ.update(JOB_URL=%r, JOB_PASS=%r)\n' % (f'https://raw.githubusercontent.com/{REPO}/{sha}/job.enc', P) + open(os.path.join(ROOT, 'colab', 'kaggle_chatterbox_job.py')).read())
    json.dump({'id': KREF, 'title': slug, 'code_file': 'main.py', 'language': 'python', 'kernel_type': 'script', 'is_private': True, 'enable_gpu': True, 'enable_internet': True,
               'dataset_sources': [], 'competition_sources': [], 'kernel_sources': []}, open(k + '/kernel-metadata.json', 'w'))
    print(run(['kaggle', 'kernels', 'push', '-p', k])[-300:], flush=True); time.sleep(30); st = ''
    while time.time() - t0 < 80 * 60:
        try: st = run(['kaggle', 'kernels', 'status', KREF]).strip().splitlines()[-1]
        except subprocess.CalledProcessError as e: st = 'status? ' + (e.stdout or '')[-100:]
        print('%4.0f с  %s' % (time.time() - t0, st), flush=True)
        if any(x in st.lower() for x in ('complete', 'error', 'cancel')): break
        time.sleep(20)
    o = d + '/out'; os.makedirs(o); subprocess.run(['kaggle', 'kernels', 'output', KREF, '-p', o], capture_output=True, text=True)
    for lg in glob.glob(o + '/*.log'):
        txt = open(lg, errors='replace').read(); open(out + '/kaggle.log', 'w').write(txt); print(txt[-3500:], flush=True)
    n = 0
    for w in sorted(glob.glob(o + '/*_v*.wav')):
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', w, '-c:a', 'libmp3lame', '-b:a', '320k', out + '/' + os.path.basename(w)[:-4] + '.mp3'], check=True); n += 1
    if os.path.exists(o + '/done.json'): shutil.copy(o + '/done.json', out + '/done.json')
    subprocess.run(['kaggle', 'kernels', 'delete', KREF, '-y'], capture_output=True)
    print('Kaggle: файлов %d за %.0f с' % (n, time.time() - t0), flush=True); return n


if __name__ == '__main__':
    sys.exit(0 if main(sys.argv[1], sys.argv[2]) else 1)
