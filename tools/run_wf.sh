#!/bin/bash
# tools/run_wf.sh <cmd> [ksrc] — запустить modal.yml и дождаться
if [ "$1" = eleven ]; then  # run_wf.sh eleven [lang] [limit] [dry 1/0] — банк голоса ElevenLabs, ветка eleven-out
  gh api repos/houlashdw/track-studio/actions/workflows/eleven.yml/dispatches -f ref=main -f "inputs[lang]=${2:-ru}" -f "inputs[limit]=${3:-2}" -f "inputs[dry]=${4:-1}" -f "inputs[gen]=${5:-}" -f "inputs[linesf]=${6:-}" -f "inputs[vid]=${7:-}" -f "inputs[st]=${8:-}" -f "inputs[model]=${9:-}" -f "inputs[var]=${10:-1}" -f "inputs[lyr]=${11:-}" || exit 1
  sleep 10; ID=$(gh api "repos/houlashdw/track-studio/actions/workflows/eleven.yml/runs?per_page=1" --jq '.workflow_runs[0].id')
  for i in $(seq 1 120); do r=$(gh api repos/houlashdw/track-studio/actions/runs/$ID --jq '[.status,.conclusion]|join(" ")'); case "$r" in completed*) break;; esac; sleep 10; done; echo "eleven $ID $r"; exit 0
fi
if [ "$1" = repmusic ]; then  # run_wf.sh repmusic <lyr-шифр> [model] [dur] — Replicate minimax music, ветка rep-out
  gh api repos/houlashdw/track-studio/actions/workflows/repmusic.yml/dispatches -f ref=main -f "inputs[lyr]=$2" -f "inputs[model]=${3:-minimax/music-2.5}" -f "inputs[dur]=${4:-0}" -f "inputs[prm]=${5:-}" -f "inputs[resume]=${6:-}" || exit 1
  sleep 10; ID=$(gh api "repos/houlashdw/track-studio/actions/workflows/repmusic.yml/runs?per_page=1" --jq '.workflow_runs[0].id')
  for i in $(seq 1 180); do r=$(gh api repos/houlashdw/track-studio/actions/runs/$ID --jq '[.status,.conclusion]|join(" ")'); case "$r" in completed*) break;; esac; sleep 10; done; echo "repmusic $ID $r"; exit 0
fi
A=(-f ref=main -f "inputs[cmd]=$1"); [ -n "$2" ] && A+=(-f "inputs[ksrc]=$2"); [ -n "$3" ] && A+=(-f "inputs[tenv]=$3"); [ -n "$4" ] && A+=(-f "inputs[tprompt]=$4")
for t in 1 2 3; do gh api repos/houlashdw/track-studio/actions/workflows/modal.yml/dispatches "${A[@]}" && break; sleep 5; done
sleep 10; ID=$(gh api "repos/houlashdw/track-studio/actions/workflows/modal.yml/runs?per_page=1" --jq '.workflow_runs[0].id')
for i in $(seq 1 100); do r=$(gh api repos/houlashdw/track-studio/actions/runs/$ID --jq '[.status,.conclusion]|join(" ")'); case "$r" in completed*) break;; esac; sleep 10; done; echo "$1 $ID $r"
