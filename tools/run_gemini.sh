#!/bin/bash
# tools/run_gemini.sh "<ТЗ>" ["сиды"] [test 1/0] — запустить gemini.yml и дождаться
for t in 1 2 3 4; do gh workflow run gemini.yml --repo houlashdw/track-studio --ref main -f "task=$1" -f "seeds=${2:-901 902}" -f "test=${3:-1}" && break; sleep 8; done
sleep 12; ID=$(gh run list --repo houlashdw/track-studio --workflow gemini.yml -L1 --json databaseId --jq '.[0].databaseId')
for i in $(seq 1 200); do r=$(gh api repos/houlashdw/track-studio/actions/runs/$ID --jq '[.status,.conclusion]|join(" ")'); case "$r" in completed*) break;; esac; sleep 60; done; echo "gemini $ID $r"
