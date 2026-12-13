"""Сервер «Трек Студии» на Modal: ACE-Step 1.5 (+ дообученная часть vc2) по запросу приложения.
POST /generate  (заголовок X-Key = секрет ts-key)  JSON:
  {"lyrics": "...", "caption": "...", "bpm": 120, "duration": 110, "voice": 1.0,   # voice: сила голоса vc2 (0 = без дообучения)
   "task": "text2music" | "lego", "beat_b64": "<mp3 нашего бита, для lego>", "seed": -1}
→ audio/mpeg (готовый трек).
Деплой: GitHub → workflow modal (cmd=deploy). Модели и адаптеры лежат в томе ts-ace (кэш между запусками)."""
import os, io, json, time, base64, glob, shutil
import modal
from typing import Optional
from fastapi import Header, HTTPException, Response

ACE = '/ace'
image = (
    modal.Image.debian_slim(python_version='3.11')
    .apt_install('git', 'ffmpeg', 'libsndfile1')
    .pip_install('uv')
    .run_commands(
        f'git clone -q --depth 1 https://github.com/ACE-Step/ACE-Step-1.5.git {ACE}',
        f'cd {ACE} && uv pip install --system --index-strategy unsafe-best-match --extra-index-url https://download.pytorch.org/whl/cu128 -e .',
    )
    .pip_install('fastapi[standard]', 'demucs==4.0.1')
)
vol = modal.Volume.from_name('ts-ace', create_if_missing=True)
app = modal.App('track-studio-ace', image=image)
VOL = '/vol'


GPU = os.environ.get('TS_GPU', 'T4')
GPU_LEGO = os.environ.get('TS_GPU_LEGO', 'L40S')   # lego (base, 30 шагов) на T4 шёл минуты; L40S в разы быстрее и по цене за трек не дороже   # L4 на этом аккаунте не стартовал (303 по таймауту) — T4


@app.cls(gpu=GPU, volumes={VOL: vol}, secrets=[modal.Secret.from_name('ts-key')], timeout=900, scaledown_window=120)
class Ace:
    @modal.enter()
    def load(self):
        import sys
        os.makedirs(VOL + '/checkpoints', exist_ok=True)
        if not os.path.islink(ACE + '/checkpoints'):
            shutil.rmtree(ACE + '/checkpoints', ignore_errors=True); os.symlink(VOL + '/checkpoints', ACE + '/checkpoints')
        os.chdir(ACE); sys.path.insert(0, ACE)
        from acestep import gpu_config   # T4 (до Ampere): ACE сам берёт fp16 → NaN; bf16 работает
        gpu_config.cuda_supports_bfloat16 = lambda *a, **k: True
        import acestep.core.generation.handler.memory_utils as _mu; _mu.cuda_supports_bfloat16 = gpu_config.cuda_supports_bfloat16
        from acestep.model_downloader import ensure_main_model, ensure_lm_model
        from acestep.handler import AceStepHandler
        from acestep.llm_inference import LLMHandler
        t0 = time.time(); ensure_main_model(); ensure_lm_model('acestep-5Hz-lm-1.7B'); vol.commit()
        self.dit = AceStepHandler(); print(self.dit.initialize_service(project_root=ACE, config_path='acestep-v15-turbo', device='cuda', offload_to_cpu=False))
        self.lm = LLMHandler(); print(self.lm.initialize(checkpoint_dir=ACE + '/checkpoints', lm_model_path='acestep-5Hz-lm-1.7B', backend='pt', device='cuda', offload_to_cpu=False))
        ad = sorted(glob.glob(VOL + '/adapters/turbo/*'))
        self.has_voice = False
        if ad:
            print(self.dit.load_lora(ad[-1])); self.has_voice = True
        print('загрузка %.0f с, голос vc2: %s' % (time.time() - t0, self.has_voice))

    def _gen(self, q):
        from acestep.inference import GenerationParams, GenerationConfig, generate_music
        voice = float(q.get('voice', 1.0)) if self.has_voice else 0.0
        if self.has_voice:
            self.dit.set_use_lora(voice > 0)
            if voice > 0: self.dit.set_lora_scale(voice)
        if not (q.get('lyrics') or '').strip(): q['lyrics'] = self._write(q.get('caption', ''), q.get('lang', 'ru'))['lyrics']   # нет текста — пишет сам
        cap = ('vc2, ' if voice > 0 else '') + q.get('caption', 'russian pop song, female vocal')
        seed = int(q.get('seed', -1))
        p = GenerationParams(task_type='text2music', thinking=True, caption=cap, lyrics=q.get('lyrics', ''), bpm=q.get('bpm') or None,
                             duration=float(q.get('duration', 110)), vocal_language=q.get('lang', 'ru'), inference_steps=8, shift=3.0, seed=seed)
        c = GenerationConfig(batch_size=1, audio_format='mp3', mp3_bitrate='192k', use_random_seed=seed < 0)
        r = generate_music(self.dit, self.lm, p, c, save_dir='/tmp/gen')
        if not (r.success and r.audios): raise RuntimeError(str(getattr(r, 'error', r)))
        return open(r.audios[0]['path'], 'rb').read()

    def _write(self, caption, lang='ru'):
        """текст песни по описанию: «простой режим» ACE (его языковая модель пишет куплеты/припев с метками)"""
        from acestep.inference import create_sample
        r = create_sample(self.lm, query=caption, instrumental=False, vocal_language=lang)
        return {'lyrics': getattr(r, 'lyrics', '') or '', 'caption': getattr(r, 'caption', '') or caption, 'bpm': getattr(r, 'bpm', None)}

    @modal.method()
    def write(self, q: dict) -> dict:
        return self._write(q.get('caption', ''), q.get('lang', 'ru'))

    @modal.method()
    def warm(self): return True

    @modal.method()
    def generate(self, q: dict) -> bytes:
        return self._gen(q)



GENRE_CAP = {'trap': 'dark melodic trap beat, heavy 808, rolling hi-hats, hard kick, crisp snare', 'drill': 'UK drill beat, sliding 808 bass, syncopated hi-hats, dark piano',
             'plugg': 'plugg beat, airy dreamy bells and soft synth melody, smooth bouncy 808, sparse drums, triplet hi-hats, mellow half-time feel',
             'rage': 'rage beat, hyper aggressive distorted supersaw synth lead, blown-out distorted 808, fast hi-hats, energetic, dark futuristic',
             'phonk': 'drift phonk beat, loud cowbell melody, heavily distorted 808, memphis drum samples, aggressive', 'jerk': 'jerk beat, fast bouncy drums, synth bass, playful',
             'pluggnb': 'pluggnb beat, smooth chords, bouncy 808, melodic', 'detroit': 'detroit trap beat, hard punchy drums, bouncy 808, piano loop',
             'atlanta': 'Atlanta trap beat, hard 808, rolling triplet hi-hats, dark synths', 'lofi': 'lofi hip hop beat, dusty drums, warm keys, vinyl crackle'}


@app.cls(gpu=GPU, volumes={VOL: vol}, timeout=900, scaledown_window=120)
class AceBeat:
    """инструментал от дообученной ACE (адаптер /adapters/beat/*); жанр → своя метка «tsbeat <жанр>»"""
    @modal.enter()
    def load(self):
        import sys
        os.makedirs(VOL + '/checkpoints', exist_ok=True)
        if not os.path.islink(ACE + '/checkpoints'):
            shutil.rmtree(ACE + '/checkpoints', ignore_errors=True); os.symlink(VOL + '/checkpoints', ACE + '/checkpoints')
        os.chdir(ACE); sys.path.insert(0, ACE)
        from acestep import gpu_config
        gpu_config.cuda_supports_bfloat16 = lambda *a, **k: True
        import acestep.core.generation.handler.memory_utils as _mu; _mu.cuda_supports_bfloat16 = gpu_config.cuda_supports_bfloat16
        from acestep.model_downloader import ensure_main_model
        from acestep.handler import AceStepHandler
        from acestep.llm_inference import LLMHandler
        ensure_main_model()
        self.dit = AceStepHandler(); print(self.dit.initialize_service(project_root=ACE, config_path='acestep-v15-turbo', device='cuda', offload_to_cpu=False))
        self.lm = LLMHandler()
        ad = sorted(glob.glob(VOL + '/adapters/beat/*')); self.has_beat = bool(ad)
        if ad: print(self.dit.load_lora(ad[-1]))
        print('бит-адаптер:', ad[-1:] or 'нет')

    @modal.method()
    def warm(self): return True

    @modal.method()
    def beat(self, q: dict) -> bytes:
        import base64 as b6, subprocess
        from acestep.inference import GenerationParams, GenerationConfig, generate_music
        g = q.get('genre', 'trap'); g = g if g in GENRE_CAP else 'trap'
        if self.has_beat: self.dit.set_use_lora(True); self.dit.set_lora_scale(float(q.get('strength', 1.0)))
        cap = ('tsbeat ' + g + ', ' if self.has_beat else '') + GENRE_CAP[g] + (', ' + q['caption'] if q.get('caption') else '') + ', instrumental'
        kw = dict(task_type='text2music')
        if q.get('ref_b64'):   # переделка референс-бита: держит его грув, звук — наш
            open('/tmp/bref.mp3', 'wb').write(b6.b64decode(q['ref_b64'])); kw = dict(task_type='cover', src_audio='/tmp/bref.mp3', audio_cover_strength=float(q.get('ref', 0.3)))
        seed = int(q.get('seed', -1))
        p = GenerationParams(**kw, caption=cap, lyrics='[Instrumental]', bpm=q.get('bpm') or None, keyscale=q.get('key') or '', duration=float(q.get('duration', 90)),
                             vocal_language='unknown', inference_steps=8, shift=3.0, seed=seed)
        r = generate_music(self.dit, self.lm, p, GenerationConfig(batch_size=1, audio_format='mp3', mp3_bitrate='192k', use_random_seed=seed < 0), save_dir='/tmp/bt')
        if not (r.success and r.audios): raise RuntimeError(str(getattr(r, 'error', r)))
        return open(r.audios[0]['path'], 'rb').read()


@app.cls(gpu=GPU_LEGO, volumes={VOL: vol}, timeout=1200, scaledown_window=300,
         enable_memory_snapshot=True, experimental_options={'enable_gpu_snapshot': True})   # снимок памяти с загруженной моделью: холодный старт секунды, а не минуты
class AceLego:
    """наш бит (из приложения) → ACE-Step «lego» допевает вокал (полная модель base) → Demucs вырезает только голос → приложение кладёт его на свой бит"""
    @modal.enter(snap=True)
    def load(self):
        import sys, torch
        os.makedirs(VOL + '/checkpoints', exist_ok=True); os.environ['TORCH_HOME'] = VOL + '/torch'
        if not os.path.islink(ACE + '/checkpoints'):
            shutil.rmtree(ACE + '/checkpoints', ignore_errors=True); os.symlink(VOL + '/checkpoints', ACE + '/checkpoints')
        os.chdir(ACE); sys.path.insert(0, ACE)
        from acestep import gpu_config
        gpu_config.cuda_supports_bfloat16 = lambda *a, **k: True
        import acestep.core.generation.handler.memory_utils as _mu; _mu.cuda_supports_bfloat16 = gpu_config.cuda_supports_bfloat16
        from acestep.model_downloader import ensure_main_model, ensure_dit_model
        from acestep.handler import AceStepHandler
        from acestep.llm_inference import LLMHandler
        t0 = time.time(); ensure_main_model(); ensure_dit_model('acestep-v15-base')
        self.dit = AceStepHandler(); print(self.dit.initialize_service(project_root=ACE, config_path='acestep-v15-base', device='cuda', offload_to_cpu=False))
        self.lm = LLMHandler()
        ad = sorted(glob.glob(VOL + '/adapters/base/*')); self.has_voice = False
        if ad: print(self.dit.load_lora(ad[-1])); self.has_voice = True
        from demucs.pretrained import get_model
        self.sep = get_model('htdemucs_ft').cuda().eval(); vol.commit()
        print('lego загрузка %.0f с, голос vc2: %s' % (time.time() - t0, self.has_voice))

    @modal.method()
    def stems(self, mp3: bytes) -> dict:
        """инструментал → дорожки Demucs (drums/bass/other) в mp3 — для разбора паттернов и звуков"""
        import subprocess, numpy as np, torch, soundfile as sf
        from demucs.apply import apply_model
        open('/tmp/in.mp3', 'wb').write(mp3); subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', '/tmp/in.mp3', '-ac', '2', '-ar', '44100', '/tmp/in.wav'], check=True)
        x, sr = sf.read('/tmp/in.wav', dtype='float32', always_2d=True)
        with torch.no_grad(): st = apply_model(self.sep, torch.from_numpy(x.T.copy())[None].cuda(), shifts=1, split=True, overlap=0.25)[0].cpu().numpy()
        out = {}
        for i, n in enumerate(self.sep.sources):
            if n == 'vocals': continue
            sf.write('/tmp/s.wav', st[i].T, sr); subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', '/tmp/s.wav', '-b:a', '128k', '/tmp/s.mp3'], check=True); out[n] = open('/tmp/s.mp3', 'rb').read()
        return out

    @modal.method()
    def warm(self): return True

    @modal.method()
    def t2m(self, q: dict) -> bytes:
        """инструментал БАЗОВОЙ моделью (без адаптеров, больше шагов) — сравнить «жужжание» с turbo"""
        from acestep.inference import GenerationParams, GenerationConfig, generate_music
        try: self.dit.set_use_lora(False)
        except Exception: pass
        p = GenerationParams(task_type='text2music', caption=q['caption'], lyrics='[Instrumental]', bpm=q.get('bpm'), keyscale=q.get('key', ''), duration=float(q.get('duration', 45)),
                             vocal_language='unknown', inference_steps=int(q.get('steps', 50)), shift=float(q.get('shift', 1.0)), seed=int(q.get('seed', 7)))
        r = generate_music(self.dit, self.lm, p, GenerationConfig(batch_size=1, audio_format='mp3', mp3_bitrate='192k', use_random_seed=False), save_dir='/tmp/t2m')
        if not (r.success and r.audios): raise RuntimeError(str(getattr(r, 'error', r)))
        return open(r.audios[0]['path'], 'rb').read()

    @modal.method()
    def lego(self, q: dict) -> bytes:
        import subprocess, numpy as np, torch, soundfile as sf
        from acestep.inference import GenerationParams, GenerationConfig, generate_music
        from demucs.apply import apply_model
        T0 = time.time(); open('/tmp/beat.mp3', 'wb').write(base64.b64decode(q['beat_b64']))
        ref = None   # референс тембра: только наш же ACE-голос (понравившийся прошлый вокал), не запись реального человека
        if q.get('ref_b64'): open('/tmp/vref.mp3', 'wb').write(base64.b64decode(q['ref_b64'])); ref = '/tmp/vref.mp3'
        voice = float(q.get('voice', 1.0)) if self.has_voice else 0.0
        if self.has_voice:
            self.dit.set_use_lora(voice > 0)
            if voice > 0: self.dit.set_lora_scale(voice)
        seed0 = int(q.get('seed', -1))
        f0max = float(q.get('f0max', 0)); tries = int(q.get('tries', 2))
        for att in range(tries):   # женский голос вышел низким (мужским) или слишком высоким («писк») → ещё раз с другим сидом
            seed = seed0 if att == 0 else (abs(seed0) + 7919 * att if seed0 >= 0 else -1)
            p = GenerationParams(task_type='lego', src_audio='/tmp/beat.mp3', instruction='Generate the vocals track based on the audio context:',
                                 caption=('vc2, ' if voice > 0 else '') + q.get('caption', 'female vocal in Russian'), lyrics=q.get('lyrics', ''), bpm=q.get('bpm') or None,
                                 vocal_language=q.get('lang', 'ru'), keyscale=q.get('key') or '', repainting_start=float(q.get('rep_start', 0.0)), repainting_end=float(q.get('rep_end', -1)), inference_steps=int(q.get('steps', 30)), seed=seed, reference_audio=ref)
            r = generate_music(self.dit, self.lm, p, GenerationConfig(batch_size=1, audio_format='wav', use_random_seed=seed < 0), save_dir='/tmp/lg')
            if not (r.success and r.audios): raise RuntimeError(str(getattr(r, 'error', r)))
            print('lego: генерация %.0f с (шагов %s)' % (time.time() - T0, q.get('steps', 30)), flush=True)
            if q.get('full'):   # «наш бит, сведённый ACE»: весь ответ ACE (наш бит в его звучании + голос) — склеено как у ACE
                subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', r.audios[0]['path'], '-b:a', '192k', '/tmp/full.mp3'], check=True); return open('/tmp/full.mp3', 'rb').read()
            x, sr = sf.read(r.audios[0]['path'], dtype='float32', always_2d=True)
            if sr != 44100:
                subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', r.audios[0]['path'], '-ar', '44100', '/tmp/lg44.wav'], check=True); x, sr = sf.read('/tmp/lg44.wav', dtype='float32', always_2d=True)
            if x.shape[1] == 1: x = np.repeat(x, 2, 1)
            with torch.no_grad():
                st = apply_model(self.sep, torch.from_numpy(x.T.copy())[None].cuda(), shifts=1, split=True, overlap=0.25)[0]
            v = st[self.sep.sources.index('vocals')].cpu().numpy().T; print('lego: +demucs %.0f с' % (time.time() - T0), flush=True)
            if q.get('full') or q.get('sex', 'f') != 'f': break
            f0 = vox_f0(v, sr); print('lego: высота голоса %.0f Гц (попытка %d)' % (f0, att + 1), flush=True)
            if f0 == 0 or (f0 >= (q.get('f0min') or 175) and not (f0max and f0 > f0max)): break
        # сдвиг ACE относительно нашего бита (огибающие атак, ±0.5 с): голос подвигаем, чтобы шёл ровно с битом
        try:
            subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', '/tmp/beat.mp3', '-ac', '1', '-ar', '44100', '/tmp/beat.wav'], check=True)
            b0, _ = sf.read('/tmp/beat.wav', dtype='float32'); m0 = st.sum(0).mean(0).cpu().numpy() - v.mean(1)   # музыка из ответа ACE (без голоса)
            H = 441
            def env(z):
                n = len(z) // H; e = np.sqrt((z[:n * H].reshape(n, H) ** 2).mean(1) + 1e-9); d = np.maximum(np.diff(np.log(e)), 0); return (d - d.mean()) / (d.std() + 1e-9)
            eb, em = env(b0), env(m0); n = min(len(eb), len(em), 3000); eb, em = eb[:n], em[:n]
            lags = range(-50, 51); cc = [float(np.dot(eb[max(0, -k):n - max(0, k)], em[max(0, k):n - max(0, -k)])) for k in lags]
            lag = list(lags)[int(np.argmax(cc))] * H   # >0: ACE запаздывает
            print('сдвиг ACE: %+.0f мс' % (lag / 44.1), flush=True)
            if lag > 0: v = np.concatenate([v[lag:], np.zeros((lag, 2), np.float32)])
            elif lag < 0: v = np.concatenate([np.zeros((-lag, 2), np.float32), v[:lag]])
            self.last_lag = lag / 44.1
        except Exception as e: print('сдвиг не вышел', e, flush=True)
        if q.get('deq', True): v = deboxx(v, sr)
        sf.write('/tmp/voc.wav', v, sr)
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', '/tmp/voc.wav', '-b:a', '192k', '/tmp/voc.mp3'], check=True)
        print('lego: всего %.0f с' % (time.time() - T0), flush=True)
        return open('/tmp/voc.mp3', 'rb').read()


def vox_f0(v, sr):
    """медиана основного тона голоса (автокорреляция по громким кускам), 0 — не понять. Жен. пение обычно 190–500 Гц, муж. 90–170"""
    import numpy as np
    m = v.mean(1); n = int(.04 * sr); hop = n; fs = []
    thr = np.percentile(np.abs(m), 90) * .3
    for i in range(0, len(m) - n, hop * 3):
        x = m[i:i + n]
        if np.abs(x).mean() < thr: continue
        x = x - x.mean(); c = np.correlate(x, x, 'full')[n - 1:]; lo, hi = int(sr / 600), int(sr / 70)
        if c[0] <= 0: continue
        k = lo + int(np.argmax(c[lo:hi])); r = c[k] / c[0]
        if r > .5: fs.append(sr / k)
    return float(np.median(fs)) if len(fs) > 10 else 0.0


def deboxx(v, sr):
    """голос из lego выходит «в бутылке»: верх (2–8 кГц) на 20–35 дБ ниже середины. Подтягиваем полосы к обычному наклону вокала
    (адаптивно по измерению, +0…+12 дБ, плавная кривая), чуть убираем коробочную середину 300–700 Гц."""
    import numpy as np
    m = v.mean(1); n = 1 << 13; hop = n // 4
    if len(m) < n * 2: return v
    fr = np.fft.rfftfreq(n, 1 / sr); win = np.hanning(n)
    fr_e = np.array([np.abs(np.fft.rfft(m[i:i + n] * win)) ** 2 for i in range(0, len(m) - n, hop * 4)])
    loud = fr_e.sum(1) > np.percentile(fr_e.sum(1), 60); P = fr_e[loud].mean(0) + 1e-12
    band = lambda a, b: 10 * np.log10(P[(fr >= a) & (fr < b)].mean())
    ref = band(200, 1000)
    tgt = [(1500, 1000, 2000, -7), (3000, 2000, 4000, -12), (6000, 4000, 8000, -18), (10000, 8000, 12000, -23), (14000, 12000, 16000, -30)]
    pts = [(20, 0.0), (250, 0.0)]; boxy = band(300, 700) - ref
    pts.append((500, -min(3.0, max(0.0, boxy + 1))))   # середина толще остального — срезаем до 3 дБ
    for c, a, b, t in tgt: pts.append((c, float(np.clip(t - (band(a, b) - ref), 0, 6))))   # больше +6 дБ подъёма — металлический звон артефактов
    pts.append((sr / 2, pts[-1][1]))
    xs = np.log10([p[0] for p in pts]); ys = [p[1] for p in pts]
    g = 10 ** (np.interp(np.log10(np.maximum(fr, 20)), xs, ys) / 20)
    print('деEQ (дБ):', ', '.join('%d Гц %+.1f' % (p[0], p[1]) for p in pts[2:-1]), flush=True)
    out = np.zeros_like(v); wsum = np.zeros(len(v))
    for i in range(0, len(v) - n, hop):
        w2 = win
        for ch in range(v.shape[1]): out[i:i + n, ch] += np.fft.irfft(np.fft.rfft(v[i:i + n, ch] * w2) * g, n) * w2
        wsum[i:i + n] += w2 * w2
    out /= np.maximum(wsum, 1e-3)[:, None]
    pk = np.abs(out).max(); pv = np.abs(v).max()
    return (out * (pv / pk if pk > pv else 1)).astype('float32')


# ---- банк для «бесконечного» разнообразия вокала: тембры, темы текста (куплет×4 + припев×4), язык — случайно по сиду ----
TIMBRES = [('clear slightly synthetic timbre, warm full chest voice mezzo-soprano, present, light vibrato', 360), ('warm close-mic pop voice, natural, upfront, relaxed mid register', 340),
           ('cool intimate voice, dry, present, sung with full tone', 330), ('clear crystalline vocaloid timbre, precise, polished, gentle, not too high', 360),
           ('melancholic emotional tender voice, slightly husky, close-mic, clear', 330), ('confident vibrant pop voice, clear, full-bodied, mid register', 360)]
LYR_BANK = {
    'ja': [('夜の街に光が揺れる|君の声が胸に響く|眠れない空を見上げて|星のかけらを数えてる', '走り出せ 夢のその先へ|輝く空を二人で越えて|離さないで この手を|未来まで届け'),
           ('窓の向こうに雨が降る|君の名前を呼んでみる|消えないままの思い出が|小さな胸を揺らしてる', 'ありがとう さよならじゃない|また会える日まで歌うよ|心の奥で光る|あの日の約束'),
           ('画面の中の世界で|私は今日も目を覚ます|ノイズの海に溺れても|君の声だけ聞こえてる', '電脳の空を駆け抜けて|光の糸をたぐり寄せる|繋がって 響いて 溶けてく|永遠のメロディ')],
    'en': [('Midnight rain on my window|I keep your light in my mind|Walking slow through the city|Nobody sees me cry', 'Stay with me tonight|Hold me till the morning light|Stay with me tonight|Say it will be alright'),
           ('Cold street under the moon|I carry the weight alone|Every night I feel the same|Waiting for you to come home', 'Take me away from here|Far from the dark and the fear|Take me away from here|Just say that you are near'),
           ('Heavy heart in the dark|Silent bells in my head|I remember how you smiled|Now the room is empty and cold', 'Never let me go|Let the night take me slow|Never let me go|Say that you will know')],
    'ru': [('Ночной город тихо дышит|Свет мерцает на стекле|Я иду по мокрым улицам|Где-то рядом ты во мне', 'Лети, не оглядывайся|Мы сильнее темноты|Эта ночь только для нас|До рассвета будем мы'),
           ('За окном шумит дождь|Я шепчу твоё имя|Память греет как огонь|Но не скажет мне прощай', 'Не отпускай, держи мой голос|Мы вернёмся в тот июль|Светит звёздная дорога|Я с тобой, а ты со мной'),
           ('Цифровой рассвет в экране|Я проснулась в шуме волн|Все слова теряют вес|Но я слышу только тебя', 'Свети, мой далёкий сигнал|Мы навсегда на одной волне|Пой со мной, пока горит свет|Мелодия не умрёт')]}


def parse_own(text):
    """свой текст пользователя → (язык, строки куплета, строки хука). Теги [Verse]/[Chorus] уважаем; без тегов хук — повторяющиеся строки"""
    import re
    kana = bool(re.search(r'[\u3040-\u30ff\u4e00-\u9fff]', text)); other = bool(re.search(r'[А-Яа-яЁёA-Za-z]{3}', text))
    lang = ('en' if other else 'ja') if kana else 'ru' if re.search(r'[А-Яа-яЁё]', text) else 'en'   # смесь кана + кириллица/латиница: ACE vocal_language='unknown' (автоопределение)
    if re.search(r'\[(chorus|hook|припев)', text, re.I):
        v, c, cur = [], [], None
        for ln in text.splitlines():
            ln = ln.strip()
            if not ln: continue
            m = re.match(r'\[(.*?)\]', ln)
            if m: cur = 'c' if re.search(r'chorus|hook|припев', m.group(1), re.I) else 'v'; continue
            (c if cur == 'c' else v).append(ln)
        return lang, v or c, c or v
    L = [x.strip() for x in text.splitlines() if x.strip() and not re.fullmatch(r'\[.*\]', x.strip())]
    st = len(L)   # первая строфа = до первого повтора первой строки
    for i in range(1, len(L)):
        if L[i].lower() == L[0].lower(): st = i; break
    S = L[:st]; rp = [i for i in range(1, len(S)) if S[i].lower() == S[i - 1].lower()]
    if rp: h0 = rp[0] - 1; return lang, S[:h0] or S[:2], S[h0:]
    k = max(2, len(S) * 2 // 3); return lang, S[:k], S[k:] or S[-2:]


def clean_line(ln, maxw=6):
    """английская строка для ACE: только простые слова, без скобок/заиканий/символов, не длиннее maxw слов (иначе ACE мямлит и звучит как чужой язык)"""
    import re
    ln = re.sub(r'\([^)]*\)', ' ', ln); ln = re.sub(r'\b(\w)(?:-\1)+-?(?=\w)', '', ln)   # эдлибы и b-b-baby
    ln = re.sub(r"\b(?:o+h+|a+h+|a+a+h*|la|na|oh|ah|hey|yeah|mm+|hmm+|woah|whoa|ay|uh|ooo+)\b", ' ', ln, flags=re.I)   # только гласные/«ааа» — ACE превращает в хор
    ln = re.sub(r"[^A-Za-z' ,.!?-]", ' ', ln.replace('-', ' ')); w = ln.split()
    return ' '.join(w[:maxw]).strip(' ,.!?')


def lyrics_for(sections, V, seed, dense=False, own=False, bpm=120):
    """текст под форму бита: интро/аутро без слов, куплет — строки куплета (строка на 2 такта), хук — припев, брейк — 2 строки припева тихо.
    Так ACE поёт там же, где бит развивается, а не сплошняком поверх всего."""
    import random
    R = random.Random(seed * 17 + 3); v = V['vlines'][:]; c = V['clines']; out = []; vi = 0
    for nm, bars in sections:
        n = len(V['vlines']) if own else max(2, bars if (dense and bpm >= 110) else bars // 2 if bpm >= 90 else max(2, bars // 3))   # rage/drill/trap — строка на такт (быстрый флоу); свой текст — куплет целиком
        if nm == 'intro': out.append('[Intro]')
        elif nm == 'outro': out.append('[Outro]')
        elif nm == 'verse':
            L = V['vlines'] if own else [v[(vi + i) % len(v)] for i in range(n)]; vi += n   # свой текст — строки по порядку
            if vi >= len(v): R.shuffle(v); vi = 0
            out.append('[Verse]\n' + '\n'.join(L))
        elif nm == 'hook': out.append('[Chorus]\n' + '\n'.join(c if own else [c[i % len(c)] for i in range(n)]))
        elif nm == 'break': out.append('[Bridge]\n' + '\n'.join(c[:2]))
    return '\n\n'.join(out)


LYR_THEMES = ['ночь и неон (night, neon lights)', 'город, который не спит', 'кибер-мир, экраны, цифровой дождь', 'любовь как игра', 'сила, я не остановлюсь', 'сладкое, но опасное', 'скорость, ночная трасса', 'одиночество в толпе, но я сияю']


EN_STYLE = ('СТИЛЬ (английский): простые общие слова обычного английского (night, light, heart, stay, cold, home), одна мысль, образно но понятно. '
            'ЗАПРЕЩЕНО: ooh, aah, la la, oh oh, na na и любые строки из одних гласных/вокализов (только слова со смыслом и согласными), выдуманные слова, звукоподражания, заикания вроде "b-b-baby", скобки и эдлибы, имена, не-английские слова, цифры, знаки кроме запятой. Строка — не больше 6 слов. ')


def write_lyrics(genre, bpm, sections, lang, seed, log=print, hint=''):
    """текст под бит нейросетью (Gemini). Возвращает текст с тегами по секциям или None (тогда — банк)."""
    import random, re, time
    key = os.environ.get('GEMINI_API_KEY')
    if not key or lang not in ('ja', 'ru', 'en'):
        print('текст: откат на банк —', 'нет GEMINI_API_KEY' if not key else 'язык не ja/ru/en', flush=True); return None
    try: from google import genai
    except Exception as e:
        print('текст: откат на банк —', 'нет google-genai: ' + str(e)[:120], flush=True); return None
    R = random.Random(seed * 31 + 5); theme = R.choice(LYR_THEMES); theme = (hint + '; ' + theme) if hint else theme; half = genre in ('plugg', 'phonk') or bpm < 110
    plan, need = [], []
    for nm, bars in sections:
        tag = {'intro': 'Intro', 'verse': 'Verse', 'hook': 'Chorus', 'break': 'Bridge', 'outro': 'Outro'}.get(nm)
        if not tag: continue
        n = 0 if nm in ('intro', 'outro') else max(2, bars // 2 if half else bars)
        if nm == 'break': n = 2
        plan.append('[%s] — %s' % (tag, ('без строк' if not n else 'ровно %d строк' % n))); need.append((tag, n))
    spl = 'не больше 6 слогов' if bpm >= 135 or genre in ('rage', 'drill') else 'не больше 8 слогов (оставляй паузы)'
    P = ('Ты автор текстов хип-хопа, рейджа и трэпа с подачей аниме-вокалоида. Жанр: %s, темп %d bpm. Тема: %s.\n'
         'Язык: %s (только этот язык, без вставок других).\n'
         'Структура СТРОГО по секциям бита, в этом порядке, каждая секция начинается с тега в отдельной строке:\n%s\n'
         'Правила: короткие ритмичные строки (%s на строку), внутренние рифмы, повторы и call-and-response; '
         'хук — одна цепляющая фраза, повторяемая; без эдлибов и скобок. '
         '%sОдна строка — одна строка текста, без нумерации и пояснений. Ответ — ТОЛЬКО текст с тегами.') % (
        genre, bpm, theme, {'ja': 'японский', 'ru': 'русский', 'en': 'английский'}[lang], '\n'.join(plan), spl, EN_STYLE if lang == 'en' else '')
    cl = genai.Client(api_key=key, http_options={'timeout': 60000})   # таймаут в миллисекундах: 60 секунд
    names = ['gemini-3.8-flash-lite', 'gemini-3.7-flash-lite', 'gemini-3.8-flash', 'gemini-4-hydrogen']
    why = 'нет ответа'
    for m in names:
        try:
            t = (cl.models.generate_content(model=m, contents=P).text or '').strip()
        except Exception as e:
            why = '%s: %s' % (m, str(e).replace(key, '*')[:120])
            log('Gemini %s: %s' % (m, str(e)[:60].replace(key, '*'))); continue
        t = re.sub(r'^```\w*\n?|```$', '', t.strip()).strip()
        if not re.search(r'\[(Intro|Verse|Chorus|Bridge|Outro)', t, re.I):
            # нет тегов: первая половина строк — куплет, вторая — хук; теги собираем сами
            L = [x.strip() for x in t.splitlines() if x.strip()]
            if len(L) < 4: why = '%s: мало строк (%d)' % (m, len(L)); log('Gemini %s: мало строк' % m); continue
            h = len(L) // 2; pools = {'Verse': L[:h], 'Bridge': L[:h], 'Chorus': L[h:]}; syn = []
            for tg, n in need:
                syn.append('[%s]' % tg)
                if n: syn += [pools[tg][k % len(pools[tg])] for k in range(n)]
            t = '\n'.join(syn); log('Gemini %s: нет тегов, собрал по половинам' % m)
        out, cur, cnt = [], None, {}
        for ln in t.splitlines():
            ln = ln.strip()
            if not ln: continue
            mt = re.fullmatch(r'\[(Intro|Verse|Chorus|Bridge|Outro)[^\]]*\]', ln, re.I)
            if mt: cur = mt.group(1).capitalize(); out.append((cur, [])); continue
            if cur and out: out[-1][1].append(ln)
        if len(out) != len(need) or any(a[0] != b[0] for a, b in zip(out, need)): why = '%s: структура не та' % m; log('Gemini %s: структура не та' % m); continue
        ok = all(abs(len(l) - n) <= max(1, n // 4) for (_, l), (_, n) in zip(out, need))
        if not ok: why = '%s: число строк не то' % m; log('Gemini %s: число строк не то' % m); continue
        res = []
        for (tg, l), (_, n) in zip(out, need):
            l = l[:n] if n else []
            while len(l) < n: l.append(l[-1] if l else '')
            if lang == 'en': l = [clean_line(x) or 'stay with me' for x in l]
            res.append('[%s]' % tg + ('\n' + '\n'.join(l) if l else ''))
        return '\n\n'.join(res), m
    print('текст: откат на банк —', why, flush=True)
    return None


# голос под жанр: тембр (+ верх f0), сила автотюна, перегруз голоса. Бит агрессивный — и голос должен быть таким же, иначе «бит один, голос другой»
GENRE_VOX = {
    'rage': [('clear female English vocal, close dry mic, melodic rap-sing, bright, confident', 400, 1.0, .1),
             ('clear female English vocal, close dry mic, punchy melodic rap-sing, energetic', 400, 1.0, .1)],
    'phonk': [('clear female English vocal, close dry mic, melodic rap-sing, calm, confident', 330, .8, .08),
              ('clear female English vocal, close dry mic, low and smooth, rhythmic', 330, .8, .08)],
    'drill': [('clear female English vocal, close dry mic, melodic rap-sing, cool, confident', 350, .85, .08),
              ('clear female English vocal, close dry mic, tight rhythm, melodic rap-sing', 350, .9, .1)],
    'trap': [('clear female English vocal, close dry mic, melodic rap-sing, emotional, smooth', 370, .95, .08),
             ('clear female English vocal, close dry mic, melodic rap-sing, warm, full-bodied', 370, .95, .08)],
    'plugg': [('clear female English vocal, close dry mic, sweet melodic rap-sing, light', 380, .9, 0),
              ('clear female English vocal, close dry mic, warm laid-back melodic singing', 360, .9, 0)]}


# пресеты голоса: ТОЛЬКО женские (всё генерирует ACE, без клонирования людей). voice — диапазон масштаба LoRA vc2, f0max/f0min — границы для пересъёмки (Гц)
VOICE_PRESETS = {
    'alt_girl': dict(gender='f', cap='clear low-key alt girl e-girl English vocal, slightly nasal, deadpan emo delivery, mid-low register', voice=(.7, .8), f0max=330, f0min=165),
    'nyasha_cute': dict(gender='f', cap='clear cute playful anime-style girl English vocal, bright soft sweet tone, young', voice=(.8, .9), f0max=420, f0min=210),
    'soft_clear': dict(gender='f', cap='soft but clear female English vocal, close and warm, gentle, articulate, not airy', voice=(.75, .85), f0max=350, f0min=185),
    'bright_pop_girl': dict(gender='f', cap='bright clear pop girl English vocal, polished, energetic, upfront', voice=(.8, .9), f0max=420, f0min=200),
    'sassy_rap_girl': dict(gender='f', cap='sassy confident female rap English vocal, rhythmic punchy flow, attitude, chesty', voice=(.75, .85), f0max=350, f0min=175),
    # описание голоса P2 (tools/eleven/make_bank.py::DESC) в тегах ACE: ~20 лет, взрослый, светлый, чуть хрипловатый-мягкий низ, ровная уверенная речитативная подача, чёткая артикуляция, живой, без «призрака»
    'p2_like': dict(gender='f', cap='young adult female vocal, about 20 years old, natural human voice, bright light timbre with a slightly husky soft low edge, not deep, clear tight articulation, confident cool relaxed rap-sung flow, steady even delivery, subtle natural breaths', voice=(.75, .85), f0max=380, f0min=175),
    'warm_lower_female': dict(gender='f', cap='warm lower-register female English vocal, smooth chest tone, relaxed', voice=(.6, .72), f0max=300, f0min=150)}
VOICE_NEG = 'solo lead vocal only, spoken-style rhythmic delivery, clear consonants, no choir, no backing vocals, no harmonies, no opera, no vibrato'


def preset_from_text(text):
    """слова подсказки → пресет голоса или None (тогда по сиду)"""
    import re
    t = (text or '').lower()
    if re.search(r'alt[ -]?girl|e-?girl|emo|альт|эмо|гот', t): return 'alt_girl'
    if re.search(r'няш|nyasha|cute|kawaii|милы|мило|anime girl|аниме', t): return 'nyasha_cute'
    if re.search(r'sassy|rap girl|дерзк|напор', t): return 'sassy_rap_girl'
    if re.search(r'lower female|low female|warm voice|низк\w* женск|тёпл\w* голос|теплый голос', t): return 'warm_lower_female'
    if re.search(r'soft|нежн|тих|gentle', t): return 'soft_clear'
    if re.search(r'bright|pop girl|ярк|светл|light voice', t): return 'bright_pop_girl'
    return None


def pick_vocal(seed, lang, genre='auto', hint='', text=''):
    """тембр, язык, текст, сила голоса и сид вокала — детерминированно из сида трека (каждый новый сид — новое сочетание).
    Пресет голоса: по словам подсказки (text), иначе по сиду из 5 пресетов (6 женских)."""
    import random
    R = random.Random(seed * 7919 + 13)
    if lang not in ('ja', 'ru', 'en'): R.random(); lang = 'en'   # авто — английский (просьба пользователя); явный ja/ru/en из приложения не трогаем
    tim, f0max, tune, vdrive = R.choice(GENRE_VOX[genre]) if genre in GENRE_VOX else R.choice(TIMBRES) + (.85, 0)
    pn = preset_from_text(text) or R.choice(list(VOICE_PRESETS))
    if not os.environ.get('TS_VOICE_LEGACY') and not preset_from_text(text): pn = 'p2_like'   # по умолчанию — голос, близкий к P2 (ElevenLabs); слова подсказки (alt girl, няша…) по-прежнему выбирают свой пресет
    P = VOICE_PRESETS[pn]
    tim = P['cap'] + ', close dry mic, ' + (tim.split('close dry mic, ', 1)[1] if 'close dry mic, ' in tim else tim)   # тембр пресета + манера жанра
    if hint: tim += ', ' + hint.replace('low-register', 'warm')
    v, c = R.choice(LYR_BANK[lang]); V = v.split('|'); C = c.split('|'); R.shuffle(V) if R.random() < .35 else None
    lyr = '[Verse]\n' + '\n'.join(V) + '\n\n[Chorus]\n' + '\n'.join(C) + '\n\n[Verse]\n' + '\n'.join(R.sample(V, len(V))) + '\n\n[Chorus]\n' + '\n'.join(C)
    return dict(lang=lang, timbre=tim, f0max=P['f0max'], f0min=P['f0min'], gender=P['gender'], preset=pn, tune=tune, vdrive=vdrive, lyrics=lyr, vlines=V, clines=C, vseed=R.randrange(1, 99999), voice=round(R.uniform(*P['voice']), 2))


# ---- Трек целиком: бит из пака в Reaper → ACE-вокал → сведение и мастер (CPU-контейнер с Reaper) ----
_SRV = os.path.dirname(os.path.abspath(__file__))
mix_image = (
    modal.Image.debian_slim(python_version='3.11')
    .apt_install('curl', 'xz-utils', 'xvfb', 'ffmpeg', 'libsndfile1', 'libgtk-3-0', 'libasound2', 'procps', 'rubberband-cli', 'unzip')
    .pip_install('numpy<2', 'scipy', 'soundfile', 'librosa==0.10.2.post1', 'fastapi[standard]', 'google-genai')
    .run_commands(
        "U=$(curl -sL https://www.reaper.fm/download.php | grep -oE 'files/[0-9.x]+/reaper[0-9a-z_]+_linux_x86_64\\.tar\\.xz' | head -1); echo \"Reaper: $U\"; "
        "curl -sL \"https://www.reaper.fm/$U\" -o /tmp/r.tar.xz && mkdir -p /tmp/rp && tar xf /tmp/r.tar.xz -C /tmp/rp && "
        "D=$(dirname $(find /tmp/rp -name install-reaper.sh | head -1)) && $D/install-reaper.sh --install /opt --quiet && test -x /opt/REAPER/reaper && rm -rf /tmp/rp /tmp/r.tar.xz")
    .add_local_file(os.path.join(_SRV, '..', 'tools', 'plug', 'install_plugins.sh'), '/tmp/install_plugins.sh', copy=True)
    .run_commands('bash /tmp/install_plugins.sh')   # свободные VST3/CLAP для Reaper (Dragonfly, Airwindows, LSP) — каталог FX; без них build.lua берёт запасные JSFX
    .add_local_dir(os.path.join(_SRV, 'daw'), '/app/daw', ignore=['__pycache__']).add_local_dir(os.path.join(_SRV, 'reaper'), '/app/reaper')
    .add_local_dir(os.path.join(_SRV, '..', 'app', 'smp'), '/app/smp')
)
PACK = os.environ.get('TS_PACK', 'pack1')


@app.cls(image=mix_image, cpu=4, memory=4096, volumes={VOL: vol}, secrets=[modal.Secret.from_name('ts-gemini')], timeout=1500, scaledown_window=300)
class Mixer:
    @modal.method()
    def warm(self): return True

    @modal.method()
    def make(self, q: dict) -> bytes:
        """q: genre, seed, lang(ja|ru), vseed, lyrics?  → mp3 готового трека (дополнительно в лог — тайминги и замеры)"""
        import sys, tempfile
        sys.path.insert(0, '/app/daw')
        os.environ['TS_BUILD_LUA'] = '/app/reaper/build.lua'
        import track

        def lego_many(qs):   # дубли голоса параллельно на разных GPU
            calls = [AceLego().lego.spawn(x) for x in qs]; out = []
            for c in calls:
                try: out.append(c.get())
                except Exception as e: print('дубль голоса упал:', str(e)[:200], flush=True)
            return out
        work = tempfile.mkdtemp(prefix='trk')
        try: vol.reload()
        except Exception: pass
        mp3, info, V, seed = build_track(q, lego_many, f'{VOL}/pack/{PACK}', '/app/smp', work, track)
        if q.get('debug'):   # для проверки: стемы и замеры в том /dbg/s<seed>
            import shutil
            dd = f'{VOL}/dbg/s{seed}'; shutil.rmtree(dd, ignore_errors=True); os.makedirs(dd)
            for n in ('beat.mp3', 'vox_raw.mp3', 'vox_fx.mp3', 'mix.log'):
                if os.path.exists(os.path.join(work, n)): shutil.copy(os.path.join(work, n), dd)
            json.dump(dict(info, voice=V['timbre'], lang=V['lang'], lyr_src=V.get('lyr_src')), open(dd + '/info.json', 'w'), ensure_ascii=False, indent=1)
        try: vol.commit()
        except Exception: pass
        return mp3


@app.function(image=mix_image, cpu=4, memory=4096, volumes={VOL: vol}, timeout=3000)
def mel_build():
    """(пере)сборка токенов и модели мелодий: петли пака → ноты в ступенях/ритм 1/16 → /vol/state/mel_tokens.json + mel_model.json (только в томе)"""
    import sys
    from concurrent.futures import ProcessPoolExecutor
    sys.path.insert(0, '/app/daw'); import melgen
    try: vol.reload()
    except Exception: pass
    pd = f'{VOL}/pack/{PACK}'; P = json.load(open(f'{pd}/pack.json')); jobs = [x for x in P if x.get('mode') in ('minor', 'major') and x.get('files', {}).get('mel')]
    print('петель в паке:', len(P), 'для транскрипции:', len(jobs), flush=True); loops = []
    with ProcessPoolExecutor(4) as ex:
        futs = [(x, ex.submit(melgen.transcribe, os.path.join(pd, x['files']['mel']), x['bpm'], x['key'], x['mode'])) for x in jobs]
        for x, f in futs:
            try: r = f.result(); loops.append(dict(id=x['id'], mode=x['mode'], wins=r['wins'], chords=r['chords']))
            except Exception as e: print('пропуск', x['id'], str(e)[:80], flush=True)
    loops = [l for l in loops if l['wins']]; M = melgen.train(loops); sd = f'{VOL}/state'; os.makedirs(sd, exist_ok=True)
    json.dump(dict(loops=loops), open(sd + '/mel_tokens.json', 'w')); json.dump(M, open(sd + '/mel_model.json', 'w')); vol.commit()
    G = melgen.Guard(loops); ov = []
    for sd_ in range(1, 9):
        seq, ch, lg = melgen.gen_notes(M, G, sd_); ov.append((lg.get('tries'), lg.get('max_overlap'), lg.get('ok')))
    print('токенов-окон:', sum(len(l['wins']) for l in loops), 'петель:', len(loops), 'проба генерации (tries, overlap, ok):', ov)


@app.local_entrypoint()
def melmodel(): mel_build.remote()


def load_recent(pack_dir):
    """последние выбранные петли (общие для всех запросов, лежат в томе рядом с паком) — чтобы соседние треки не повторяли мелодию"""
    try: return json.load(open(os.path.join(os.path.dirname(os.path.dirname(pack_dir)), 'state', 'recent.json')))
    except Exception: return {}


def save_recent(pack_dir, info):
    d = os.path.join(os.path.dirname(os.path.dirname(pack_dir)), 'state'); os.makedirs(d, exist_ok=True); p = os.path.join(d, 'recent.json')
    try: r = json.load(open(p))
    except Exception: r = {}
    bs = lambda i: i.rsplit('_L', 1)[0]
    r['A'] = (r.get('A', []) + [bs(info['A'])])[-6:]; r['mels'] = (r.get('mels', []) + [bs(m) for m in info.get('mels', [])[1:]])[-8:]
    json.dump(r, open(p, 'w'))


def build_track(q, lego_many, pack_dir, smp, work, track, log=lambda m: print(m, flush=True)):
    """общая сборка трека: жанр → голос под жанр → бит (Reaper) → дубли голоса через lego_many(список заданий) → сведение.
    lego_many(qs) → список mp3 голоса (по одному на задание). Работает и в Modal, и на раннере GitHub с голосом на Kaggle."""
    import random as _r, re
    import secrets
    try: seed = int(q.get('seed', 0))
    except Exception: seed = 0
    if seed <= 0: seed = secrets.randbelow(900000) + 1   # без сида — всегда свежий случайный (раньше был фиксированный 1: каждый трек одинаковый)
    PM = track.packmod.parse_prompt(q.get('prompt') or q.get('style') or ''); g = q.get('genre', 'auto')
    track.packmod.CTX['pm'] = PM; track.packmod.CTX['publish_safe'] = bool(q.get('publish_safe', False)); track.packmod.CTX['recent'] = load_recent(pack_dir); track.packmod.CTX['gen_mel'] = bool(q.get('gen_mel', False)); track.packmod.CTX['state_dir'] = os.path.join(os.path.dirname(os.path.dirname(pack_dir)), 'state')
    if g not in track.packmod.GENRES: g = PM['genre'] if PM['genre'] in track.packmod.GENRES else _r.Random(seed).choice(track.packmod.GENRES)   # жанр решаем ДО голоса, чтобы голос был под бит; слово жанра в подсказке — приоритет
    V = pick_vocal(seed, q.get('lang', 'auto'), g, PM['vox'], (q.get('prompt') or '') + ' ' + (q.get('style') or ''))
    own = bool((q.get('lyrics') or '').strip()) and q['lyrics'].strip() != '[Instrumental]'
    if own: V['lang'], V['vlines'], V['clines'] = parse_own(q['lyrics']); V['lyrics'] = q['lyrics']   # свой текст: язык по письму, куплет/хук разложены по секциям бита
    st = (q.get('style') or '').strip()
    if st and re.search(r'distort|bitcrush|noisy|cheap mic', st, re.I): V['vdrive'] = max(float(V['vdrive']), 0.2)
    V['vdrive'] = min(max(float(V['vdrive']), 0.1), 0.2)
    V['lofi'] = False and bool(re.search(r'bitcrush|bit crush|lo-?fi|cheap mic|distort', st, re.I))
    log('голос: ' + json.dumps({k: V[k] for k in ('lang', 'preset', 'timbre', 'f0max', 'tune', 'vdrive', 'vseed', 'voice')}, ensure_ascii=False))

    def sing(beat_mp3, bpm, key=None, sections=None, takes=1, window=True, attempt=0):
        lyr = None
        if sections and not own:
            if 'gem' not in V:
                try: V['gem'] = write_lyrics(g, bpm, sections, V['lang'], seed, log, PM['theme'])
                except Exception as e: log('Gemini: сбой %s' % type(e).__name__); V['gem'] = None
            if V['gem']: lyr = V['gem'][0]; V['lyr_src'] = 'Gemini ' + V['gem'][1]
        if lyr is None:
            lyr = V['lyrics'] if not sections else lyrics_for(sections, V, seed, g in ('rage', 'drill', 'trap') and not own, own, bpm); V['lyr_src'] = 'свой' if own else 'банк'
        log('текст: ' + V['lyr_src'])
        track.VOX_CTX = dict(lyrics=re.sub(r'\[[^\]]*\]', ' ', lyr), lang=V['lang'], preset=V['preset'])   # для отбора дублей по разборчивости (voxpick)
        # окно пения: от затакта первой вокальной секции до конца последнего хука. ACE не слушает теги [Intro]/[Outro] и поёт по всей длине сплошняком,
        # из-за чего слова размазаны мимо секций бита; с окном (repaint в lego) вне его остаётся голый бит, а строки текста раскладываются только по вокальным секциям
        win = None
        if sections and window:
            BARs = 240 / bpm; t = 0; vs = []
            for nm_, n_ in sections:
                if nm_ in ('verse', 'hook', 'break'): vs.append((t * BARs, (t + n_) * BARs))
                t += n_
            if vs: win = (round(max(0.0, vs[0][0] - .25 * BARs), 2), round(min(vs[-1][1] + .5 * BARs, t * BARs), 2))
        if win: lyr = re.sub(r'\[(?:Intro|Outro)[^\]]*\]\s*', '', lyr).strip(); V['win'] = win
        else: V['win'] = None
        log('текст: %s | тональность: %s' % (lyr.replace('\n', ' / ')[:300], key))
        qq = dict(beat_b64=base64.b64encode(beat_mp3).decode(), bpm=bpm, key=key or '', lang=V['lang'], lyrics=lyr,
                  caption=(V['timbre'] + ', melodic rap-sing, clear diction, slow phrasing with pauses, ' + VOICE_NEG) if (V['lang'] == 'en' or q.get('ext_render')) else ('clear %s vocal, close dry mic, clear diction, ' % 'female' + VOICE_NEG),
                  seed=V['vseed'], voice=float(q.get('voice', V['voice'])), sex=V['gender'], steps=int(q.get('steps', 30)), f0max=float(V['f0max']), f0min=float(V['f0min']), tries=3)
        if win: qq.update(rep_start=win[0], rep_end=win[1])
        def var(i):   # ext_render: A/B внутри запуска (TS_EXT_AB=1): нечётные дубли — язык «unknown» (авто), со второй пары — 50 шагов; TS_CAPS='тег1||тег2' — свои caption по кругу (пресеты рэп-голоса)
            cp = [c.strip() for c in (os.environ.get('TS_CAPS') or '').split('||') if c.strip()]
            nr = max(1, len([f for f in (os.environ.get('TS_REF_FILE') or '').split(',') if f])); cv = {'caption': cp[(i // nr) % len(cp)]} if (q.get('ext_render') and cp) else {}
            if not (q.get('ext_render') and os.environ.get('TS_EXT_AB')): return cv
            return dict(cv, lang='unknown' if i % 2 else V['lang'], steps=50 if i >= 2 else int(q.get('steps', 30)))
        out = lego_many([dict(qq, seed=V['vseed'] + 7919 * i + 104729 * attempt, tries=1 if takes > 1 else 3, **var(i)) for i in range(max(1, takes))])   # с дублями — без пересъёмки каждого
        if not out: raise RuntimeError('все дубли голоса упали')
        return out if takes > 1 else out[0]
    if q.get('ext_render'):   # бит рисует локальный движок (ktrack mode=localbeat), сведение — ffmpeg
        import ext_track
        mp3, info = ext_track.make_track_ext(q['ext_render'], g, seed, work, sing, log=log, vstyle=dict(tune=float(q.get('tune', .6)), drive=0.0), want=float(q.get('want', -3.0)))
        info['seed'] = seed; info['voice_preset'] = V['preset']; info['lyr_src'] = V.get('lyr_src')
        if isinstance(info.get('vox'), dict): info['vox']['win'] = V.get('win')
        if isinstance(info.get('vox'), dict) and info['vox'].get('vox_pick'): info['vox_pick'] = info['vox']['vox_pick']
        return mp3, info, V, seed
    mp3, info = track.make_track(pack_dir, g, seed, work, sing, smp, q.get('drums', 'kit'), vstyle=dict(tune=V['tune'], drive=V['vdrive'], lofi=V.get('lofi', False)), log=log, instrumental=bool(q.get('instrumental')))
    if isinstance(info.get('vox'), dict): info['vox']['win'] = V.get('win')
    if isinstance(info.get('vox'), dict) and info['vox'].get('vox_pick'): info['vox_pick'] = info['vox']['vox_pick']
    info['seed'] = seed; info['voice_preset'] = V['preset']; info['voice_lora'] = V['voice']; info.get('prompt_match', {}).update(vocal=V['timbre'], lyr_theme=PM['theme'] or None, lyr_src=V.get('lyr_src'), genre_pick=g)
    try: save_recent(pack_dir, info)
    except Exception as e: log('recent: не записался %s' % str(e)[:80])
    log('трек: ' + json.dumps(info, ensure_ascii=False, default=float))
    return mp3, info, V, seed


cover_image = (
    modal.Image.debian_slim(python_version='3.11')
    .pip_install('torch==2.5.1', 'diffusers==0.31.0', 'transformers==4.46.3', 'accelerate==1.1.1', 'safetensors', 'pillow', 'numpy<2', 'fastapi[standard]')
)
COVER_MODEL = 'stabilityai/sdxl-turbo'   # открытая (без логина HF), 1-4 шага
COVER_STYLE = ('glitchcore webcore anime illustration, emo anime girl, huge empty dark eyes, messy disheveled hair, black and white manga ink sketch, '
               'rough scratchy linework, photocopy xerox, collage, datamosh, digital noise, scanlines, CRT artifacts, pixel blocks, '
               'dark grimy early 2000s internet aesthetic, album cover art, no text')
COVER_NEG = 'photo, realistic, 3d, text, letters, watermark, logo, colorful cartoon, chibi cute pastel, signature, caption, blurry, lowres'
COVER_COMP = [
    'extreme close-up portrait of a face, big hollow black eyes staring at viewer, tangled hair',
    'lonely girl sitting small in a vast empty void, wide shot, dark empty space, halo above head',
    'face torn apart by glitch, shifted slices, duplicated eyes, broken data, fragmented portrait, angel wings',
]
COVER_ACC = ['acid cyan accents', 'electric blue accents', 'red accents', 'cyan and red accents']
COVER_MOOD = {'trap': 'cold night mood', 'drill': 'cold foggy menacing mood', 'plugg': 'sleepy dreamy mood', 'rage': 'chaotic violent mood',
              'phonk': 'smoky drift skull mood', 'pop': 'lonely glowing mood', 'house': 'strobe club mood', 'rock': 'noisy raw mood',
              'lofi': 'rainy lonely mood', 'rnb': 'smoky velvet mood', 'detroit': 'cold industrial mood'}


def cover_prompt(q):
    import random, re
    r = random.Random(int(q.get('seed', 1)) * 31 + int(q.get('variant', 0)) * 7919)
    g = str(q.get('genre', '') or '').lower()
    comp = COVER_COMP[(int(q.get('seed', 1)) + int(q.get('variant', 0))) % 3]
    parts = [COVER_STYLE, comp, r.choice(COVER_ACC)]
    if g in COVER_MOOD: parts.append(COVER_MOOD[g])
    for k in ('style', 'lyrics'):   # CLIP понимает только английский: берём ASCII-текст как настроение
        t = re.sub(r'\[[^\]]*\]', ' ', str(q.get(k) or '')); t = [x.strip() for x in t.split('\n') if x.strip()]
        t = t[0][:90] if t else ''
        if t and re.fullmatch(r"[A-Za-z0-9 ,.'\-!?]+", t): parts.append(t + ' mood')
    return ', '.join(parts)


def cover_post(im, seed, variant=0):
    """глитч-постобработка (PIL/numpy), детерминированно по сиду; умеренно, чтобы картинка читалась"""
    import numpy as np
    from PIL import Image, ImageFilter
    rng = np.random.RandomState((int(seed) * 7 + int(variant) * 13 + 5) % (2 ** 31))
    rec = (int(seed) + int(variant)) % 3
    im = im.convert('RGB'); W, H = im.size
    g = np.asarray(im.convert('L'), dtype=np.float32) / 255.
    # ксерокс: контраст + порог/постеризация
    k = (6, 9, 4)[rec]; g = np.clip((g - .5) * (1.5, 1.9, 1.4)[rec] + .5 + rng.uniform(-.05, .05), 0, 1)
    lv = np.floor(g * k) / (k - 1) if rec != 1 else (g > rng.uniform(.42, .55)).astype(np.float32)
    lv = np.clip(lv, 0, 1)
    pal = [  # (тени, света) / акцент: тритон через среднюю точку
        ((8, 8, 12), (236, 236, 232), (0, 235, 255)),
        ((10, 6, 8), (232, 228, 224), (235, 20, 40)),
        ((6, 8, 20), (225, 235, 255), (30, 70, 255)),
    ][rec]
    dk, lt, ac = [np.array(c, np.float32) for c in pal]
    base = dk[None, None] * (1 - lv[..., None]) + lt[None, None] * lv[..., None]
    # акцент на средних тонах и в паре случайных вертикальных зон
    mid = ((g > .3) & (g < .55)).astype(np.float32)[..., None]
    ys, xs = np.mgrid[0:H, 0:W]
    zone = np.zeros((H, W, 1), np.float32); x0 = rng.randint(0, W // 2); zone[:, x0:x0 + rng.randint(W // 10, W // 4)] = 1
    am = np.clip(mid * .85 + zone * .35 * (g[..., None] > .5), 0, 1) if rec != 2 else np.clip(mid, 0, 1)
    out = base * (1 - am) + (ac * (.55 + .45 * g[..., None])) * am
    # сдвиг RGB-каналов
    sh = int(rng.randint(4, 13)); ang = rng.choice([-1, 1])
    out[..., 0] = np.roll(out[..., 0], sh * ang, 1); out[..., 2] = np.roll(out[..., 2], -sh * ang, 1)
    if rng.rand() < .5: out[..., 1] = np.roll(out[..., 1], sh // 2, 0)
    # глитч-полосы
    for _ in range(int(rng.randint(3, 9))):
        y = rng.randint(0, H - 8); h = rng.randint(max(4, H // 60), H // 14); d = rng.randint(-W // 8, W // 8)
        out[y:y + h] = np.roll(out[y:y + h], d, 1)
    # мозаика-блоки
    for _ in range(int(rng.randint(2, 4))):
        bw = rng.randint(W // 10, W // 4); bh = rng.randint(H // 14, H // 6); x = rng.randint(0, W - bw); y = rng.randint(0, H - bh); p = int(rng.choice([8, 12, 16]))
        blk = out[y:y + bh, x:x + bw]; sm = blk[::p, ::p]
        out[y:y + bh, x:x + bw] = np.repeat(np.repeat(sm, p, 0), p, 1)[:bh, :bw]
    # скан-линии, зерно, ксерокс-шум
    out *= np.where(ys % 4 < 2, 1.0, .82)[..., None]
    out += rng.normal(0, 14 + 6 * (rec == 1), (H, W, 1)) + rng.normal(0, 5, (H, W, 3))
    sp = rng.rand(H, W) < .004; out[sp] = 255; out[rng.rand(H, W) < .004] = 0
    img = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))
    return img.filter(ImageFilter.GaussianBlur(.5)) if rec == 0 else img


@app.cls(image=cover_image, gpu=os.environ.get('TS_GPU_COVER', 'L4'), volumes={VOL: vol}, timeout=300, scaledown_window=60)
class Cover:
    @modal.enter()
    def load(self):
        import torch
        from diffusers import AutoPipelineForText2Image
        os.environ['HF_HOME'] = VOL + '/models/hf'; t0 = time.time()
        self.pipe = AutoPipelineForText2Image.from_pretrained(COVER_MODEL, torch_dtype=torch.float16, variant='fp16', cache_dir=VOL + '/models/hf').to('cuda')
        try: vol.commit()
        except Exception as e: print('commit', e)
        print('cover: модель %.0f с' % (time.time() - t0))

    @modal.method()
    def warm(self): return 1

    @modal.method()
    def gen(self, q: dict) -> bytes:
        import torch
        t0 = time.time(); p = cover_prompt(q); N = int(q.get('size', 768))
        g = torch.Generator('cuda').manual_seed(int(q.get('seed', 1)) * 1000 + int(q.get('variant', 0)))
        im = self.pipe(prompt=p, negative_prompt=COVER_NEG, width=N, height=N, num_inference_steps=int(q.get('steps', 4)), guidance_scale=float(q.get('cfg', 1.3)), generator=g).images[0]
        im = cover_post(im, q.get('seed', 1), q.get('variant', 0))
        b = io.BytesIO(); im.save(b, 'JPEG', quality=92); print('cover %.1f с: %s' % (time.time() - t0, p[:160]))
        return b.getvalue()


web_image = modal.Image.debian_slim(python_version='3.11').pip_install('fastapi[standard]')


@app.function(image=web_image, cpu=0.25, memory=256, volumes={VOL: vol}, secrets=[modal.Secret.from_name('ts-key')], scaledown_window=300)
@modal.concurrent(max_inputs=20)
@modal.asgi_app(label='track-studio-ace-ace-web')
def web():
    """лёгкий веб без GPU: принимает запросы сразу (раньше веб жил в GPU-классе и сам ждал загрузки модели — лишний холодный старт)"""
    from fastapi import FastAPI, Request
    from fastapi.middleware.cors import CORSMiddleware
    api = FastAPI(docs_url=None, redoc_url=None)
    api.add_middleware(CORSMiddleware, allow_origins=['*'], allow_methods=['POST', 'GET', 'OPTIONS'], allow_headers=['*'])
    ok = lambda k: bool(k) and k == os.environ.get('TS_KEY')

    @api.get('/ping')
    def ping(warm: Optional[str] = None):   # warm=lego|beat|ace — заранее будим нужный GPU, пока человек пишет текст
        try:
            for w in (warm or '').split(','):
                if w == 'lego': AceLego().warm.spawn()
                elif w == 'beat': AceBeat().warm.spawn()
                elif w == 'ace': Ace().warm.spawn()
                elif w == 'cover': Cover().warm.spawn()
                elif w == 'track': Mixer().warm.spawn(); AceLego().warm.spawn()
        except Exception as e: print('warm', e)
        return {'ok': True, 'voice': True}

    @api.post('/generate')
    async def gen(request: Request, x_key: Optional[str] = Header(default=None)):
        if not ok(x_key): raise HTTPException(status_code=401, detail='bad key')
        try: b = await Ace().generate.remote.aio(await request.json())
        except Exception as e: raise HTTPException(status_code=500, detail=str(e)[:300])
        return Response(content=b, media_type='audio/mpeg')

    @api.post('/lyrics')
    async def lyrics(request: Request, x_key: Optional[str] = Header(default=None)):
        if not ok(x_key): raise HTTPException(status_code=401, detail='bad key')
        try: return await Ace().write.remote.aio(await request.json())
        except Exception as e: raise HTTPException(status_code=500, detail=str(e)[:300])

    @api.post('/lego')   # долго → задание; приложение спрашивает /job/<id>
    async def lego(request: Request, x_key: Optional[str] = Header(default=None)):
        if not ok(x_key): raise HTTPException(status_code=401, detail='bad key')
        q = await request.json()
        if not q.get('beat_b64'): raise HTTPException(status_code=400, detail='нет бита')
        return {'id': (await AceLego().lego.spawn.aio(q)).object_id}

    @api.post('/beat')
    async def beat(request: Request, x_key: Optional[str] = Header(default=None)):
        if not ok(x_key): raise HTTPException(status_code=401, detail='bad key')
        return {'id': (await AceBeat().beat.spawn.aio(await request.json())).object_id}

    @api.post('/track')   # трек целиком: бит (Reaper) + вокалоид-голос + мастер → задание, результат через /job/<id>
    async def track(request: Request, x_key: Optional[str] = Header(default=None)):
        if not ok(x_key): raise HTTPException(status_code=401, detail='bad key')
        return {'id': (await Mixer().make.spawn.aio(await request.json())).object_id}

    @api.post('/cover')   # рисованная обложка (SDXL-Turbo): {seed, style, genre, lyrics?, variant?} → {"jpg": base64}
    async def cover(request: Request, x_key: Optional[str] = Header(default=None)):
        if not ok(x_key): raise HTTPException(status_code=401, detail='bad key')
        try: b = await Cover().gen.remote.aio(await request.json())
        except Exception as e: raise HTTPException(status_code=500, detail=str(e)[:300])
        return {'jpg': base64.b64encode(b).decode()}

    @api.post('/rate')   # оценка слушателя: {seed, tags[], genre?, lang?} → строка в /vol/state/ratings.jsonl (без текстов и личных данных)
    async def rate(request: Request, x_key: Optional[str] = Header(default=None)):
        if not ok(x_key): raise HTTPException(status_code=401, detail='bad key')
        q = await request.json(); okt = {'хомяк', 'призрак', 'каша', 'пусто', 'огонь'}
        rec = dict(t=int(time.time()), seed=int(q.get('seed') or 0), tags=[t for t in (q.get('tags') or []) if t in okt][:5],
                   genre=str(q.get('genre') or '')[:12], lang=str(q.get('lang') or '')[:6], ver=str(q.get('ver') or '')[:8])
        os.makedirs(VOL + '/state', exist_ok=True)
        with open(VOL + '/state/ratings.jsonl', 'a') as f: f.write(json.dumps(rec, ensure_ascii=False) + '\n')
        try: vol.commit()
        except Exception as e: print('rate commit', e)
        return {'ok': True}

    @api.get('/job/{jid}')
    def job(jid: str, x_key: Optional[str] = Header(default=None), k: Optional[str] = None):
        if not ok(x_key or k): raise HTTPException(status_code=401, detail='bad key')
        try: b = modal.FunctionCall.from_id(jid).get(timeout=0)
        except TimeoutError: return Response(status_code=202, content=b'{"state":"running"}', media_type='application/json')
        except Exception as e: raise HTTPException(status_code=500, detail=str(e)[:300])
        return Response(content=b, media_type='audio/mpeg')
    return api


@app.local_entrypoint()
def main(out: str = 'test_out.mp3'):
    t0 = time.time()
    b = Ace().generate.remote({'lyrics': '[Verse]\nГород спит, а я не сплю опять\nЗвёзды падают в мою тетрадь\n\n[Chorus]\nМы горим, мы горим до утра\nНебо светит, начинается игра',
                               'caption': 'sad emotional russian pop ballad, soft piano, intimate female vocal', 'bpm': 80, 'duration': 45, 'seed': 11})
    open(out, 'wb').write(b); print('тест: %d КБ за %.0f с' % (len(b) // 1024, time.time() - t0))


STYLE_TESTS = [   # проверка, слушается ли ACE слов про подачу/тембр/высоту/перегруз (одни и те же текст и сид)
    ('rap_trap', 'modern russian trap, hard 808, rolling hi-hats, confident female rap vocal in Russian, rhythmic fast flow, punchy delivery'),
    ('rap_dark_low', 'dark russian drill, sliding 808, low husky female rap vocal in Russian, aggressive, deep voice'),
    ('pop_high_airy', 'dreamy russian pop, bright synths, high-pitched airy breathy female vocal in Russian, soft and gentle'),
    ('pop_powerful', 'russian pop rock anthem, big drums, powerful belting female vocal in Russian, strong chest voice'),
    ('pop_distorted', 'russian alt rock, distorted guitars, gritty distorted saturated female vocal in Russian, raw and edgy'),
    ('pop_clean', 'russian pop ballad, piano, clean clear polished female vocal in Russian, crisp diction'),
]
LYR_RAP = '[Verse]\nЯ на районе, свет фонарей\nВсё, что хотела, теперь у дверей\nМама, не плачь, я стала сильней\nДеньги не главное, главное — с ней\n\n[Hook]\nНочью не сплю, я пишу этот трек\nКаждая строчка — один мой побег'
LYR_POP = '[Verse]\nГород спит, а я не сплю опять\nЗвёзды падают в мою тетрадь\n\n[Chorus]\nМы горим, мы горим до утра\nНебо светит, начинается игра'


@app.local_entrypoint()
def styles(outdir: str = 'styles_out', voice: float = 1.0):
    os.makedirs(outdir, exist_ok=True); a = Ace()
    for name, cap in STYLE_TESTS:
        t0 = time.time()
        b = a.generate.remote({'caption': cap, 'lyrics': LYR_RAP if name.startswith('rap') else LYR_POP, 'duration': 40, 'seed': 21, 'voice': voice})
        open(f'{outdir}/{name}_v{int(voice * 10)}.mp3', 'wb').write(b); print(name, '%.0f с' % (time.time() - t0), flush=True)


GENRES = {   # жанр приложения → описание для ACE (инструментал) и темп
    'trap': ('modern trap instrumental, hard 808 bass, rolling hi-hats, snare on 3, dark synth melody', 140),
    'drill': ('UK drill instrumental, sliding 808 bass, syncopated hi-hats, dark piano', 142),
    'plugg': ('plugg instrumental, soft bells, airy synth pads, bouncy 808, light hi-hats', 150),
    'rage': ('rage trap instrumental, distorted supersaw synth lead, heavy 808, aggressive', 155),
    'phonk': ('drift phonk instrumental, cowbell melody, distorted 808, aggressive drums', 130),
    'pop': ('modern pop instrumental, punchy drums, bright synths, warm bass, catchy chords', 118),
    'house': ('deep house instrumental, four on the floor kick, offbeat hi-hats, groovy bassline, chords', 124),
    'rock': ('pop rock instrumental, live drums, distorted electric guitars, bass guitar', 135),
    'lofi': ('lofi hip hop instrumental, dusty drums, jazzy electric piano chords, vinyl crackle, mellow bass', 85),
    'rnb': ('modern r&b instrumental, smooth electric piano, deep sub bass, crisp snaps, lush pads', 95),
}


@app.local_entrypoint()
def instr(outdir: str = 'instr_out', per: int = 4):
    """учебный набор для нашего инструментала: ACE делает инструменталы по жанрам → Demucs раскладывает на ударные/бас/остальное"""
    import json
    os.makedirs(outdir, exist_ok=True); a = Ace(); lg = AceLego(); meta = {}
    for g, (cap, bpm) in GENRES.items():
        for k in range(per):
            t0 = time.time()
            try:
                b = a.generate.remote({'caption': cap, 'lyrics': '[Instrumental]', 'bpm': bpm, 'duration': 30, 'seed': 1000 + k, 'voice': 0})
                st = lg.stems.remote(b)
            except Exception as e: print(g, k, 'ошибка', e, flush=True); continue
            open(f'{outdir}/{g}_{k}_mix.mp3', 'wb').write(b)
            for n, v in st.items(): open(f'{outdir}/{g}_{k}_{n}.mp3', 'wb').write(v)
            meta[f'{g}_{k}'] = {'genre': g, 'bpm': bpm, 'caption': cap}; print(g, k, '%.0f с' % (time.time() - t0), flush=True)
    json.dump(meta, open(f'{outdir}/meta.json', 'w'), indent=1)


HY_BPM = {'trap': 140, 'drill': 142, 'plugg': 150, 'rage': 160, 'phonk': 130, 'detroit': 100}
HY_KEY = {'trap': 'C# minor', 'drill': 'F minor', 'plugg': 'E major', 'rage': 'G minor', 'phonk': 'A minor', 'detroit': 'B minor'}


@app.local_entrypoint()
def hybrid_src(outdir: str = 'hy', genres: str = 'trap,phonk,plugg', seed: int = 5):
    """гибрид: ИИ-бит (дообученная ACE) → Demucs → берём мелодию (other) + бас/барабаны как ориентир сетки и нот"""
    os.makedirs(outdir, exist_ok=True); ab, lg = AceBeat(), AceLego(); meta = {}
    for g in genres.split(','):
        t0 = time.time()
        b = ab.beat.remote({'genre': g, 'bpm': HY_BPM.get(g, 140), 'key': HY_KEY.get(g, ''), 'duration': 60, 'seed': seed})
        st = lg.stems.remote(b)
        open(f'{outdir}/{g}_full.mp3', 'wb').write(b)
        for n, v in st.items(): open(f'{outdir}/{g}_{n}.mp3', 'wb').write(v)
        meta[g] = {'bpm': HY_BPM.get(g, 140), 'key': HY_KEY.get(g, '')}; print(g, '%.0f с' % (time.time() - t0), flush=True)
    json.dump(meta, open(f'{outdir}/meta.json', 'w'))


@app.local_entrypoint()
def buzz_ab(outdir: str = 'bz', seed: int = 7):
    """одно и то же описание: turbo+наш адаптер (8 шагов) против базовой модели (50 шагов) — где меньше «жужжания»"""
    os.makedirs(outdir, exist_ok=True); ab, lg = AceBeat(), AceLego()
    for g in ('trap', 'plugg'):
        q = {'genre': g, 'bpm': HY_BPM[g], 'key': HY_KEY[g], 'duration': 45, 'seed': seed}
        open(f'{outdir}/{g}_turbo_lora.mp3', 'wb').write(ab.beat.remote(q))
        cap = GENRE_CAP[g] + ', instrumental'
        for st in (32, 60):
            open(f'{outdir}/{g}_base_{st}.mp3', 'wb').write(lg.t2m.remote({'caption': cap, 'bpm': HY_BPM[g], 'key': HY_KEY[g], 'duration': 45, 'seed': seed, 'steps': st}))
        print(g, 'готово', flush=True)


LYR_JA = '[Verse]\n夜の街に光が揺れる\n君の声が胸に響く\n\n[Chorus]\n走り出せ 夢のその先へ\n輝く空を二人で越えて'
VOC_CAP = {'ja': 'anime vocaloid style female vocal in Japanese', 'ru': 'anime vocaloid style female vocal in Russian'}
VOC_TAG = ', clear slightly synthetic timbre, warm mid-range mezzo-soprano, close-mic dry upfront, comfortable low-mid register, light vibrato, clear diction, J-pop'


@app.local_entrypoint()
def vocal_for(beat: str, out: str, bpm: int = 0, lang: str = 'ru', seed: int = 5, voice: float = 1.0, steps: int = 30, f0max: float = 380.0):
    """вокалоид-аниме голос под готовый бит (mp3 из Reaper) → чистый вокал-стем, уже подвинутый под бит"""
    q = dict(beat_b64=base64.b64encode(open(beat, 'rb').read()).decode(), bpm=bpm or None, lang=lang, lyrics=LYR_JA if lang == 'ja' else LYR_POP,
             caption=VOC_CAP.get(lang, VOC_CAP['ru']) + VOC_TAG, seed=seed, voice=voice, sex='f', steps=steps, f0max=f0max, tries=3)
    t0 = time.time(); b = AceLego().lego.remote(q); open(out, 'wb').write(b); print('вокал %s: %d КБ за %.0f с' % (lang, len(b) // 1024, time.time() - t0))


@app.local_entrypoint()
def track_test(outdir: str = 'trk', genre: str = 'plugg', seed: int = 1, lang: str = 'ja'):
    os.makedirs(outdir, exist_ok=True); t0 = time.time()
    b = Mixer().make.remote(dict(genre=genre, seed=seed, lang=lang)); open(f'{outdir}/track_{genre}_{lang}.mp3', 'wb').write(b)
    print('трек %s/%s: %d КБ, всего %.0f с' % (genre, lang, len(b) // 1024, time.time() - t0))


@app.local_entrypoint()
def covers(outdir: str = 'cov'):
    """4 тестовые обложки (разные сиды/жанры)"""
    os.makedirs(outdir, exist_ok=True); c = Cover()
    tests = [('drill', dict(seed=802, genre='drill', style='dark aggressive uk drill')), ('lofi', dict(seed=7, genre='lofi', style='sad rainy night, soft', lyrics='[Verse]\nCity lights are fading in the rain')),
             ('phonk', dict(seed=5, genre='phonk')), ('rage', dict(seed=104, genre='rage', style='chaotic distorted'))]
    for n, q in tests:
        t0 = time.time(); b = c.gen.remote(q); open(f'{outdir}/cover_{n}.jpg', 'wb').write(b); print('обложка %s: %.1f с' % (n, time.time() - t0), flush=True)
