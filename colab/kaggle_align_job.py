"""Kaggle GPU: вокал + выравнивание по буквам для банка спетых слогов.
Для каждого flac задания: если имя кончается на _voc — это уже вокал, иначе Demucs htdemucs (MIT) → вокал.
Затем Whisper large-v3 (MIT, ru, word timestamps) → сегменты текста; wav2vec2 ru CTC (jonatasgrosman/wav2vec2-large-xlsr-53-russian, Apache-2.0)
+ torchaudio forced_align → время каждой буквы. Выход: <имя>_voc.wav (моно 32 кГц), <имя>_align.json {segs:[{s,e,text,ch:[[буква,t0,t1,score]]}]}."""
import os, subprocess, json, glob, time
W = '/kaggle/working'; T0 = time.time()
def sh(c): print('$', c[:200], flush=True); return subprocess.run(c, shell=True).returncode
sh(f'wget -q -O /tmp/job.enc "{os.environ["JOB_URL"]}"')
sh('openssl enc -d -aes-256-cbc -pbkdf2 -iter 200000 -in /tmp/job.enc -out /tmp/job.tgz -pass env:JOB_PASS && mkdir -p /tmp/job && tar -xzf /tmp/job.tgz -C /tmp/job && ls -la /tmp/job')
sh('pip install -q demucs soundfile openai-whisper transformers')
for f in sorted(glob.glob('/tmp/job/*.flac')):
    b = os.path.basename(f)[:-5]
    if b.endswith('_voc'): sh(f'ffmpeg -v error -y -i "{f}" -ac 1 -ar 32000 "{W}/{b}.wav"'); continue
    sh(f'python -m demucs --two-stems=vocals -n htdemucs -d cuda -o /tmp/sep "{f}"')
    v = f'/tmp/sep/htdemucs/{b}/vocals.wav'
    if os.path.exists(v): sh(f'ffmpeg -v error -y -i "{v}" -ac 1 -ar 32000 "{W}/{b}_voc.wav"')
CODE = r'''
import glob, json, os, re, torch, numpy as np, soundfile as sf, librosa, whisper, torchaudio
from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor
W = "/kaggle/working"; dev = "cuda"
wm = whisper.load_model("large-v3", device=dev)
mid = "jonatasgrosman/wav2vec2-large-xlsr-53-russian"; proc = Wav2Vec2Processor.from_pretrained(mid); am = Wav2Vec2ForCTC.from_pretrained(mid).to(dev).eval()
voc = proc.tokenizer.get_vocab(); blank = proc.tokenizer.pad_token_id; sep = voc.get("|")
for f in sorted(glob.glob(W + "/*_voc.wav")):
    y, sr = sf.read(f, dtype="float32"); y16 = librosa.resample(y, orig_sr=sr, target_sr=16000)
    r = wm.transcribe(y16, language="ru", word_timestamps=True, condition_on_previous_text=False, no_speech_threshold=.5)
    segs = []
    for sg in r["segments"]:
        s, e, tx = float(sg["start"]), float(sg["end"]), sg["text"].strip()
        a = y16[int(max(0, s - .15) * 16000): int((e + .15) * 16000)]; off = max(0, s - .15)
        if len(a) < 1600 or not tx: continue
        clean = re.sub(r"[^а-яё ]", "", tx.lower().replace("ё", "е")).split()
        toks = []; chars = []
        for wi, w in enumerate(clean):
            for c in w:
                if c in voc: toks.append(voc[c]); chars.append(c)
            if sep is not None and wi < len(clean) - 1: toks.append(sep); chars.append(" ")
        if not toks: continue
        with torch.no_grad():
            iv = proc(a, sampling_rate=16000, return_tensors="pt").input_values.to(dev); em = torch.log_softmax(am(iv).logits, -1)
        if em.shape[1] < len(toks): continue
        try:
            al, sc = torchaudio.functional.forced_align(em, torch.tensor([toks], dtype=torch.int32, device=dev), blank=blank)
        except Exception as ex: print("align fail", ex); continue
        al = al[0].cpu().numpy(); sc = sc[0].exp().cpu().numpy(); fr = (len(a) / 16000) / em.shape[1]
        spans = torchaudio.functional.merge_tokens(torch.tensor(al), torch.tensor(sc))
        ch = [[chars[i], round(off + sp.start * fr, 3), round(off + sp.end * fr, 3), round(float(sp.score), 3)] for i, sp in enumerate(spans) if i < len(chars)]
        segs.append(dict(s=s, e=e, text=tx, ch=ch, words=[[w["word"], w["start"], w["end"], w.get("probability", 0)] for w in sg.get("words", [])]))
    json.dump(dict(segs=segs), open(f[:-8] + "_align.json", "w"), ensure_ascii=False); print(f, len(segs), flush=True)
'''
open('/tmp/job_al.py', 'w').write(CODE)
r = sh(f'cd /tmp && python /tmp/job_al.py 2>&1 | grep -v "%|" | tail -40 | tee {W}/al.log')
json.dump(dict(rc=r, sec=round(time.time() - T0)), open(W + '/done.json', 'w'))
