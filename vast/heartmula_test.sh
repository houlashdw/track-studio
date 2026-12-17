#!/bin/bash
# Vast: тест HeartMuLa 3B (Apache-2.0) на русском тексте. Результаты раздаются по HTTP из /out (порт 8000), инстанс удаляет workflow.
mkdir -p /out && cd /out
# страховка по времени: максимум 75 мин жизни
(sleep 4500; curl -s -X DELETE -H "Authorization: Bearer $CONTAINER_API_KEY" "https://console.vast.ai/api/v0/instances/$CONTAINER_ID/") > /dev/null 2>&1 &
(python3 -m http.server 8000 -d /out > /dev/null 2>&1 &)
exec > /out/log.txt 2>&1; set -x; T0=$(date +%s)
nvidia-smi --query-gpu=name,memory.total --format=csv
apt-get update -qq && apt-get install -y -qq ffmpeg git build-essential > /dev/null
export TORCHDYNAMO_DISABLE=1
pip install -q uv && uv venv /v --python 3.10 -q && git clone -q --depth 1 https://github.com/HeartMuLa/heartlib /hl
uv pip install -q --python /v/bin/python -e /hl huggingface_hub demucs soundfile "pyarrow==17.0.0"
/v/bin/python -c "import torchtune, heartlib" && echo IMPORT_OK
/v/bin/python - <<'P'
from huggingface_hub import snapshot_download as s
s("HeartMuLa/HeartMuLaGen", local_dir="/ck"); s("HeartMuLa/HeartMuLa-oss-3B-happy-new-year", local_dir="/ck/HeartMuLa-oss-3B"); s("HeartMuLa/HeartCodec-oss-20260123", local_dir="/ck/HeartCodec-oss")
P
cat > /tmp/run.py <<'P'
import sys, runpy, numpy as np, soundfile as sf, torchaudio
def _save(p, w, sr, **k):   # torchaudio.save требует torchcodec (CUDA 13) → пишем wav через soundfile
    sf.write(str(p), np.asarray(w.detach().cpu().numpy()).T, int(sr))
torchaudio.save = _save
sys.argv = sys.argv[1:]
if sys.argv[0] == "-m": sys.argv = sys.argv[1:]; runpy.run_module(sys.argv[0], run_name="__main__", alter_sys=True)
else: runpy.run_path(sys.argv[0], run_name="__main__")
P
cat > /tmp/l.txt <<'L'
[Verse]
Ночь на проводах, город не спит
Неон по лужам тихо бежит
Я иду сквозь дым и холодный свет
Мне до рассвета дела нет

[Chorus]
Гори, гори, моя звезда
Не отпускай меня никогда
Гори, гори, моя звезда
Не отпускай меня никогда
L
i=0
for tags in "female vocal,russian,dark,phonk,trap,808,melodic rap" "female vocal,russian,pop,synthwave,emotional,clear vocals" "female vocal,russian,dark,trap,melodic,clear vocals"; do
  i=$((i+1)); echo "$tags" > /tmp/t.txt; t=$(date +%s)
  cd /hl && /v/bin/python /tmp/run.py examples/run_music_generation.py --model_path=/ck --version=3B --lyrics /tmp/l.txt --tags /tmp/t.txt --save_path /out/hm$i.wav --max_audio_length_ms 70000 --lazy_load true
  echo "hm$i $(( $(date +%s) - t )) s" >> /out/times.txt
  /v/bin/python /tmp/run.py -m demucs --two-stems=vocals -n htdemucs -o /tmp/sep /out/hm$i.wav > /dev/null 2>&1 && ffmpeg -v error -y -i /tmp/sep/htdemucs/hm$i/vocals.wav -b:a 160k /out/hm${i}_voc.mp3; ffmpeg -v error -y -i /out/hm$i.wav -b:a 192k /out/hm$i.mp3 && rm -f /out/hm$i.wav
done
echo "{\"total\": $(( $(date +%s) - T0 ))}" > /out/done.json
# страховка: через 20 мин инстанс удаляет сам себя (ключ инстанса), даже если workflow не забрал результат
(sleep 1200; curl -s -X DELETE -H "Authorization: Bearer $CONTAINER_API_KEY" "https://console.vast.ai/api/v0/instances/$CONTAINER_ID/") &
