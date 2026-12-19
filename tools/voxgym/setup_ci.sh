#!/bin/bash
# зависимости и модели для вокс-джима на раннере GitHub (Ubuntu): всё с GitHub, без внешних голосов
set -e
pip install -q numpy scipy soundfile librosa pyloudnorm onnxruntime sherpa-onnx playwright cma
mkdir -p /root/asr_models ~/.cache/voxgym; M=${ASR_MODELS:-$HOME/asr_models}; mkdir -p "$M"; export ASR_MODELS="$M"; echo "ASR_MODELS=$M" >> "${GITHUB_ENV:-/dev/null}"
for m in base small; do
  [ -d "$M/sherpa-onnx-whisper-$m" ] || curl -sL --retry 3 "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-whisper-$m.tar.bz2" | tar xj -C "$M"
done
# DNSMOS (dev-критик): код MIT, модели в репо Microsoft DNS-Challenge под CC-BY-4.0; в приложение не входит
curl -sL --retry 3 -o ~/.cache/voxgym/sig_bak_ovr.onnx https://raw.githubusercontent.com/microsoft/DNS-Challenge/master/DNSMOS/DNSMOS/sig_bak_ovr.onnx
ls -la ~/.cache/voxgym "$M"
