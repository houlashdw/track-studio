"""Kaggle GPU (T4 / 2xT4): тест открытой модели MiniMax Music 3 (MiniMaxAI/MiniMax-Music3, diffusers ModularPipeline, bf16, оффлоад).
Запуск: kvc.yml script=kaggle_mm3_job.py (вход job.json — заглушка). Порядок: 1) LICENSE+README модели -> license.json/README в выход;
2) скачать веса (~57 ГБ) в самый свободный каталог; 3) 3 песни ~60 с (EN женский трэп/фонк, RU тот же стиль, EN мелодичный рэп мужской),
время/память на песню в mm3_report.json; 4) demucs htdemucs_ft -> vocals/no_vocals; 5) всё в mm3_out.tgz (+ mm3.log, mm3_report.json, license.json).
Тексты оригинальные. Ключей HF не нужно (репо открытое). Бюджет времени MM3_BUDGET_MIN (по умолчанию 60) — после него новые песни не стартуют."""
import os, sys, json, time, subprocess, shutil, glob

W = '/kaggle/working'; T0 = time.time(); BUDGET = float(os.environ.get('MM3_BUDGET_MIN', '70')) * 60
LOG = open(W + '/mm3.log', 'a')
REPO = 'MiniMaxAI/MiniMax-Music3'


def P(*a):
    s = ' '.join(str(x) for x in a); print(s, flush=True); LOG.write(s + '\n'); LOG.flush()


def sh(c, check=False, timeout=None):
    P('$', c[:220]); p = subprocess.Popen(c, shell=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors='replace'); out = []
    try:
        for ln in p.stdout:
            out.append(ln); P(ln.rstrip()[:300]) if len(out) < 4000 else None
        p.wait(timeout=timeout)
    except Exception as e:
        p.kill(); P('sh прерван', repr(e)[:100])
    return p.returncode


def freegb(d):
    try: return shutil.disk_usage(d).free / 2**30
    except Exception: return -1


P('start'); sh('nvidia-smi --query-gpu=index,name,memory.total --format=csv; free -g | head -2; df -h / /tmp /kaggle/working /kaggle/temp 2>&1 | head -8; python --version')
sh('pip install -q "huggingface_hub[hf_transfer]" soundfile psutil demucs 2>&1 | tail -2')
sh('pip install -q "git+https://github.com/huggingface/diffusers@dafe3733fcfdbf3c48915fe77be3aef65b5d6a2d" transformers accelerate sentencepiece 2>&1 | tail -3')
sh('python -c "import torch,diffusers,transformers;print(torch.__version__,diffusers.__version__,transformers.__version__,torch.cuda.device_count())"')

# --- 1. лицензия и README первым делом
from huggingface_hub import hf_hub_download, snapshot_download, list_repo_files
lic = {}
for fn in ('LICENSE', 'LICENSE.md', 'LICENSE.txt', 'README.md', 'NOTICE', 'USE_POLICY.md', 'ACCEPTABLE_USE_POLICY.md'):
    try:
        p = hf_hub_download(REPO, fn, local_dir='/tmp/mm3_meta'); lic[fn] = open(p, errors='replace').read(); P('получен', fn, len(lic[fn]))
    except Exception as e: P('нет', fn, repr(e)[:80])
try: lic['_files'] = list_repo_files(REPO)
except Exception as e: lic['_files'] = repr(e)[:100]
P('файлы репо:', json.dumps(lic['_files'])[:1500])
json.dump(lic, open(W + '/license.json', 'w'), ensure_ascii=False)
for k in ('LICENSE', 'LICENSE.md', 'LICENSE.txt'):
    if k in lic: P('=== LICENSE (начало) ===\n' + lic[k][:6000])

# --- 2. веса
cands = [d for d in ('/kaggle/temp', '/tmp', '/kaggle/working') if os.path.isdir(d)]; base = max(cands, key=freegb)
P('диск для весов', base, '%.0f ГБ свободно' % freegb(base)); MD = base + '/mm3'
os.environ['HF_HUB_ENABLE_HF_TRANSFER'] = '1'; os.environ['HF_HOME'] = base + '/hf'
t = time.time()
try: snapshot_download(REPO, local_dir=MD, max_workers=8)
except Exception as e: P('ОШИБКА скачивания', repr(e)[:300])
P('веса: %.0f с, %.1f ГБ' % (time.time() - t, sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(MD) for f in fs) / 2**30 if os.path.isdir(MD) else 0))

SONGS = [
    dict(id='a_en_f', prompt='Genre: dark trap, phonk. BPM: 140. Key: F minor. Dark, heavy and hypnotic, cold atmosphere, building into the chorus. '
         'Vocals: female lead, breathy and confident, rhythmic delivery, light doubles in the chorus. Arrangement: deep distorted 808 bass, crisp trap hi-hats, cowbell, dark minor synth melody, sparse pads.',
         lyrics='[Verse]\nNeon rain on a broken street\nShadows follow my heavy feet\nGhost in the glass, I do not look back\nMidnight engine on a silver track\n[Chorus]\nBurn it down, let the night take me\nBurn it down, I was born to be free\n'),
    dict(id='b_ru_f', prompt='Genre: dark trap, phonk. BPM: 140. Key: F minor. Dark, heavy and hypnotic, cold atmosphere, building into the chorus. '
         'Vocals: female lead in Russian, breathy and confident, rhythmic delivery, light doubles in the chorus. Arrangement: deep distorted 808 bass, crisp trap hi-hats, cowbell, dark minor synth melody, sparse pads.',
         lyrics='[Verse]\nНочь стучит в окно холодным дождём\nТень за мной идёт, мы вдвоём идём\nГород спит, а я не могу уснуть\nТёмный путь, мне дальше не свернуть\n[Chorus]\nГори, гори, не оглядывайся\nТише, тише, я не сдаюсь\n'),
    dict(id='c_en_m', prompt='Genre: melodic rap, trap soul. BPM: 128. Key: A minor. Moody and emotional, spacious, nocturnal. '
         'Vocals: male lead, melodic rap with light auto-tune, smooth flow, stacked harmonies in the chorus. Arrangement: soft 808 bass, rolling hi-hats, airy piano and guitar loop, warm pads.',
         lyrics='[Verse]\nCounting stars on a quiet ride\nRolling slow with the city lights\nPromises that I never kept\nWhispers in the dark where I slept\n[Chorus]\nTake me home, take me home tonight\nHold me close till the morning light\n'),
]
DUR = float(os.environ.get('MM3_DUR', '45'))
json.dump(dict(songs=SONGS, dur=DUR, md=MD, budget=BUDGET, t0=T0), open('/tmp/mm3_job.json', 'w'), ensure_ascii=False)

GEN = r'''
import os, sys, json, time, traceback, gc
import torch, soundfile as sf
J = json.load(open('/tmp/mm3_job.json')); mode = sys.argv[1]; out = '/kaggle/working/songs'; os.makedirs(out, exist_ok=True)
rep = []
def ram():
    import psutil; return round(psutil.Process().memory_info().rss / 2**30, 1)
from diffusers import ModularPipeline
t = time.time()
if mode == 'A':   # как в README: авто-оффлоад на CPU + послойный стриминг языковой модели
    from diffusers import ComponentsManager
    from diffusers.hooks import apply_group_offloading
    mgr = ComponentsManager(); mgr.enable_auto_cpu_offload(device='cuda')
    pipe = ModularPipeline.from_pretrained(J['md'], components_manager=mgr); pipe.load_components(dtype=torch.bfloat16)
    apply_group_offloading(pipe.language_model, onload_device=torch.device('cuda'), offload_type='leaf_level', use_stream=True)
else:             # B: стриминг на диск (мало ОЗУ)
    from diffusers import ComponentsManager
    from diffusers.hooks import apply_group_offloading
    mgr = ComponentsManager(); mgr.enable_auto_cpu_offload(device='cuda')
    pipe = ModularPipeline.from_pretrained(J['md'], components_manager=mgr); pipe.load_components(dtype=torch.bfloat16)
    apply_group_offloading(pipe.language_model, onload_device=torch.device('cuda'), offload_type='leaf_level', offload_to_disk_path=J['md'] + '_offl')
print('загрузка %.0f с, ОЗУ %s ГБ' % (time.time() - t, ram()), flush=True)
for s in J['songs']:
    if time.time() - J['t0'] > J['budget'] and rep: print('бюджет времени исчерпан, пропуск', s['id'], flush=True); continue
    if os.path.exists('%s/%s.wav' % (out, s['id'])): continue
    torch.cuda.reset_peak_memory_stats(); t = time.time(); r = dict(id=s['id'], mode=mode)
    try:
        a = pipe(prompt=s['prompt'], lyrics=s['lyrics'], audio_duration=J['dur'], generator=torch.Generator('cuda').manual_seed(7), output='audios')[0]
        import numpy as np; x = (a.T.float().cpu().numpy() if hasattr(a, 'float') else np.asarray(a).T.astype('float32')); sf.write('%s/%s.wav' % (out, s['id']), x, pipe.sampling_rate)
        r.update(ok=True, sec=round(time.time() - t, 1), dur=round(len(x) / pipe.sampling_rate, 1), sr=pipe.sampling_rate)
    except Exception as e:
        r.update(ok=False, err=repr(e)[:400], sec=round(time.time() - t, 1)); traceback.print_exc()
    r['gpu_peak_gb'] = [round(torch.cuda.max_memory_allocated(i) / 2**30, 2) for i in range(torch.cuda.device_count())]; r['ram_gb'] = ram()
    rep.append(r); print('ПЕСНЯ', json.dumps(r), flush=True)
    json.dump(rep, open('/kaggle/working/mm3_report_%s.json' % mode, 'w'))
    if not r['ok'] and 'out of memory' in r.get('err', '').lower(): break
'''
open('/tmp/mm3_gen.py', 'w').write(GEN)
for mode in ('A', 'B'):
    done = glob.glob(W + '/songs/*.wav')
    if len(done) >= len(SONGS) or (done and time.time() - T0 > BUDGET): break
    if time.time() - T0 > BUDGET + 600: break
    P('=== генерация, вариант', mode); sh(f'python /tmp/mm3_gen.py {mode}', timeout=max(600, BUDGET + 900 - (time.time() - T0)))
    if glob.glob(W + '/songs/*.wav'): break
    sh('nvidia-smi --query-gpu=memory.used --format=csv; free -g | head -2'); shutil.rmtree(MD + '_offl', ignore_errors=True)

# --- 4. demucs
songs = sorted(glob.glob(W + '/songs/*.wav')); res = {}
for f in songs:
    b = os.path.basename(f)[:-4]; t = time.time()
    r = sh(f'python -m demucs --two-stems=vocals -n htdemucs_ft -d cuda -o /tmp/sep "{f}"', timeout=900)
    if r != 0: r = sh(f'python -m demucs --two-stems=vocals -n htdemucs -d cuda -o /tmp/sep "{f}"', timeout=900)
    for nm in ('vocals', 'no_vocals'):
        for m in ('htdemucs_ft', 'htdemucs'):
            q = f'/tmp/sep/{m}/{b}/{nm}.wav'
            if os.path.exists(q): sh(f'ffmpeg -v error -y -i "{q}" -c:a flac "{W}/songs/{b}_{nm}.flac"'); break
    res[b] = dict(rc=r, sec=round(time.time() - t, 1))
# --- 5. выход
rep = []
for f in sorted(glob.glob(W + '/mm3_report_*.json')): rep += json.load(open(f))
json.dump(dict(songs=rep, demucs=res, total_sec=round(time.time() - T0)), open(W + '/mm3_report.json', 'w'), ensure_ascii=False)
for f in songs: sh(f'ffmpeg -v error -y -i "{f}" -c:a flac "{f[:-4]}.flac" && rm -f "{f}"')
LOG.flush(); sh(f'cd {W} && tar -czf mm3_out.tgz songs license.json mm3_report.json mm3.log && rm -rf songs && ls -la')
P('готово', round(time.time() - T0))
