#!/bin/bash
# tools/enc_in.sh <папка_со_стемами> <выход> — упаковать (flac) и зашифровать для раннера ключом in-key (ветка in-key, in_pub.pem); закрытый ключ — только в томе ts-ace Modal.
# Выход: <выход>/rm_in.key (RSA-OAEP пароль) и rm_in.enc (AES-256-CBC tar). Потом: git init в <выход>, push -f в ветку rm-in; раннер ktrack.yml mode=reapermix расшифровывает.
set -e; S="$1"; O="$2"; mkdir -p "$O"; T=$(mktemp -d); P=$(openssl rand -hex 24)
git -C "$(dirname "$0")/.." show github/in-key:in_pub.pem > "$T/pub.pem" 2>/dev/null || git -C "$(dirname "$0")/.." show origin/in-key:in_pub.pem > "$T/pub.pem"
for f in "$S"/*.wav; do ffmpeg -v error -y -i "$f" -c:a flac "$T/$(basename "${f%.wav}").flac"; done; cp "$S"/*.json "$T/" 2>/dev/null || true
tar -czf "$T/in.tgz" -C "$T" $(cd "$T" && ls *.flac *.json 2>/dev/null)
printf %s "$P" | openssl pkeyutl -encrypt -pubin -inkey "$T/pub.pem" -pkeyopt rsa_padding_mode:oaep -out "$O/rm_in.key"
openssl enc -aes-256-cbc -pbkdf2 -iter 200000 -salt -in "$T/in.tgz" -out "$O/rm_in.enc" -pass "pass:$P"; rm -rf "$T"; ls -la "$O"
