"""Kaggle T4: банк обложек FLUX.1 [schnell] (Apache-2.0) без гейта. Трансформер — GGUF (city96/FLUX.1-schnell-gguf), остальное — негейтовая diffusers-копия
(проверка: anonymous model_info, gated=False и тег license:apache-2.0, иначе кандидат пропускается; ни один не подошёл -> остановка, без обхода).
Вход job.json {items:[{id,scene,mood,style,seed,prompt}], res, steps, budget, tag}. Выход: imgs_<tag>.tgz (WebP 768 q80), meta_<tag>.json, probe.json, flux.log."""
import os, sys, json, time, subprocess, glob, gc, re
W = '/kaggle/working'; T0 = time.time(); LOG = open(W + '/flux.log', 'a')
def log(*a):
    s = ' '.join(str(x) for x in a); print(s, flush=True); LOG.write('%5.0f %s\n' % (time.time() - T0, s)); LOG.flush()
def sh(c):
    log('$', c[:160]); return subprocess.run(c, shell=True).returncode
sh(f'wget -q -O /tmp/job.enc "{os.environ["JOB_URL"]}"')
sh('openssl enc -d -aes-256-cbc -pbkdf2 -iter 200000 -in /tmp/job.enc -out /tmp/job.tgz -pass env:JOB_PASS && mkdir -p /tmp/job && tar -xzf /tmp/job.tgz -C /tmp/job')
J = json.load(open('/tmp/job/job.json')); ITEMS = J['items']; RES = J['res']; STEPS = J.get('steps', 4); BUDGET = J.get('budget', 4500); TAG = J.get('tag', 't')
sh('pip install -q -U "diffusers>=0.33" gguf sentencepiece protobuf accelerate huggingface_hub pillow 2>&1 | tail -2')
import torch
from huggingface_hub import HfApi, hf_hub_download
api = HfApi(); PROBE = {'gpu': torch.cuda.get_device_name(0) if torch.cuda.is_available() else None, 'ngpu': torch.cuda.device_count()}

def info(repo):
    try:
        m = api.model_info(repo, files_metadata=False)
        return dict(repo=repo, gated=m.gated, tags=[t for t in m.tags if t.startswith('license') or t in ('diffusers', 'gguf')], files=[s.rfilename for s in m.siblings][:80])
    except Exception as e: return dict(repo=repo, err=str(e)[:200])
def free(i): return i.get('err') is None and not i.get('gated') and 'license:apache-2.0' in i.get('tags', [])

# 1. GGUF трансформер
gg = info('city96/FLUX.1-schnell-gguf'); PROBE['gguf'] = {k: gg.get(k) for k in ('repo', 'gated', 'tags', 'err')}
if not free(gg): PROBE['stop'] = 'gguf repo gated or not apache-2.0'; json.dump(PROBE, open(W + '/probe.json', 'w')); log('STOP', PROBE); sys.exit(0)
ggf = sorted(f for f in gg['files'] if f.endswith('.gguf')); PROBE['gguf_files'] = ggf
pref = [f for q in ('Q6_K', 'Q5_K_S', 'Q8_0', 'Q4_K_S') for f in ggf if q in f]; GFILE = pref[0] if pref else ggf[0]
# 2. негейтовая diffusers-копия (токенайзеры, T5/CLIP, VAE, конфиги)
cands = ['black-forest-labs/FLUX.1-schnell']
try: cands += [m.id for m in api.list_models(search='FLUX.1-schnell', sort='downloads', limit=40) if m.id not in cands]
except Exception as e: log('search', e)
BASE = None; PROBE['base_tried'] = []
for c in cands:
    i = info(c); PROBE['base_tried'].append({k: i.get(k) for k in ('repo', 'gated', 'tags', 'err')})
    if free(i) and 'model_index.json' in i['files'] and any(f.startswith('text_encoder_2/') for f in i['files']) and any(f.startswith('vae/') for f in i['files']) and not re.search(r'lite|dev|fp8|gguf|nf4|int|bnb', c, re.I):
        BASE = c; break
if not BASE: PROBE['stop'] = 'no ungated apache-2.0 diffusers copy'; json.dump(PROBE, open(W + '/probe.json', 'w')); log('STOP', PROBE); sys.exit(0)
PROBE['base'] = BASE; PROBE['gguf_file'] = GFILE; log('base', BASE, 'gguf', GFILE); json.dump(PROBE, open(W + '/probe.json', 'w'))

from diffusers import FluxPipeline, FluxTransformer2DModel, GGUFQuantizationConfig
dev = 'cuda'
# 3. эмбеддинги промптов (T5 bf16 на GPU, потом освобождаем)
t = time.time()
pipe = FluxPipeline.from_pretrained(BASE, transformer=None, vae=None, torch_dtype=torch.bfloat16).to(dev)
EMB = []
with torch.no_grad():
    for it in ITEMS:
        pe, pp, _ = pipe.encode_prompt(it['prompt'], prompt_2=None, device=dev, max_sequence_length=256); EMB.append((pe.cpu(), pp.cpu()))
del pipe; gc.collect(); torch.cuda.empty_cache(); log('T5 эмбеддинги %d за %.0f с' % (len(EMB), time.time() - t))
# 4. трансформер GGUF + VAE
gp = hf_hub_download('city96/FLUX.1-schnell-gguf', GFILE); log('gguf скачан', os.path.getsize(gp) >> 20, 'МБ')
def build(dt):
    tr = FluxTransformer2DModel.from_single_file(gp, quantization_config=GGUFQuantizationConfig(compute_dtype=dt), torch_dtype=dt, config=BASE, subfolder='transformer')
    p = FluxPipeline.from_pretrained(BASE, transformer=tr, text_encoder=None, text_encoder_2=None, tokenizer=None, tokenizer_2=None, torch_dtype=dt).to(dev)
    p.vae.enable_tiling(); return p
def gen(p, k, dt, res):
    pe, pp = EMB[k]; g = torch.Generator(dev).manual_seed(ITEMS[k]['seed'])
    return p(prompt_embeds=pe.to(dev, dt), pooled_prompt_embeds=pp.to(dev, dt), num_inference_steps=STEPS, guidance_scale=0.0, height=res, width=res, max_sequence_length=256, generator=g).images[0]
def okimg(im):
    import numpy as np; a = np.asarray(im.convert('L'), dtype='float32'); return bool(np.isfinite(a).all() and a.std() > 3)
DT = torch.float16; p = build(DT); t = time.time(); im = gen(p, 0, DT, RES); log('первая (fp16) %.1f с, ok=%s' % (time.time() - t, okimg(im)))
if not okimg(im):
    del p; gc.collect(); torch.cuda.empty_cache(); DT = torch.bfloat16; p = build(DT); t = time.time(); im = gen(p, 0, DT, RES); log('первая (bf16) %.1f с, ok=%s' % (time.time() - t, okimg(im)))
PROBE['dtype'] = str(DT); PROBE['vram_gb'] = round(torch.cuda.max_memory_allocated() / 2**30, 1)
# 5. генерация
os.makedirs('/tmp/img', exist_ok=True); meta = []; tg = time.time(); done = 0
for k, it in enumerate(ITEMS):
    if time.time() - T0 > BUDGET: log('бюджет времени исчерпан на', k); break
    t = time.time()
    try: im = im if k == 0 else gen(p, k, DT, RES)
    except Exception as e: log('ошибка', it['id'], str(e)[:200]); torch.cuda.empty_cache(); continue
    im.resize((768, 768), 1).save('/tmp/img/%s.webp' % it['id'], 'WEBP', quality=80, method=6)
    meta.append(dict(it, res=RES, steps=STEPS, model='FLUX.1-schnell', gguf=GFILE, sec=round(time.time() - t, 1), bytes=os.path.getsize('/tmp/img/%s.webp' % it['id']))); done += 1
    if k % 10 == 0: log('%d/%d, %.1f с/шт' % (k + 1, len(ITEMS), (time.time() - tg) / done))
PROBE['sec_per_img'] = round((time.time() - tg) / max(1, done), 1); PROBE['done'] = done; PROBE['total_sec'] = round(time.time() - T0)
json.dump(meta, open(W + f'/meta_{TAG}.json', 'w'), ensure_ascii=False); json.dump(PROBE, open(W + '/probe.json', 'w'))
sh(f'tar -czf {W}/imgs_{TAG}.tgz -C /tmp/img .'); log('готово', PROBE)
