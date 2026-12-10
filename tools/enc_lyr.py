#!/usr/bin/env python3
"""Шифрует файл (текст песни) для input `lyr` workflow'ов: ключ in-key (ветка in-key, in_pub.pem) -> строка «RSA(пароль):AES(файл)» в base64.
python3 tools/enc_lyr.py файл [in_pub.pem]   (пишет строку в stdout; сам текст не печатается)"""
import sys, os, base64, subprocess, secrets
f = sys.argv[1]; pub = sys.argv[2] if len(sys.argv) > 2 else '/tmp/in_pub.pem'
p = secrets.token_hex(16)
k = subprocess.run(['openssl', 'pkeyutl', '-encrypt', '-pubin', '-inkey', pub, '-pkeyopt', 'rsa_padding_mode:oaep'], input=p.encode(), capture_output=True, check=True).stdout
e = subprocess.run(['openssl', 'enc', '-aes-256-cbc', '-pbkdf2', '-iter', '200000', '-in', f, '-pass', 'pass:' + p], capture_output=True, check=True).stdout
print(base64.b64encode(k).decode() + ':' + base64.b64encode(e).decode())
