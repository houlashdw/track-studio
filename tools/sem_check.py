#!/usr/bin/env python3
"""Проверка app/lib/sem.json (лексикон концептов для генератора).

Запуск: python3 tools/sem_check.py [путь]   (по умолчанию app/lib/sem.json)
Код выхода 1 при ошибках. Дубликаты ключей — отчёт; допустимо ≤2 % повторов.
"""
import json
import os
import re
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT = os.path.join(ROOT, "app", "lib", "sem.json")

AXES = ["dark", "aggr", "dream", "glitch", "dens", "swing", "warm", "space", "grit", "tempo"]
MODES = {"minor", "harmonic", "phrygian", "dorian", "major", "mixolydian", "lydian",
         "phrygian dominant", "melodic minor", "pentatonic minor", "pentatonic major"}
TAGS = {"piano", "bell", "glass", "strings", "brass", "choir-less pad", "pad", "pluck", "arp",
        "saw", "supersaw", "fm", "organ", "guitar", "harp", "flute", "marimba", "808", "sub",
        "reese", "stab", "lead", "noise", "vinyl", "tape", "glitch", "bitcrush", "distort", "fuzz",
        "reverse", "stutter", "chop", "bright", "dark", "wide", "dry", "clean", "lofi", "phonk",
        "rage", "drill", "trap", "plugg", "jump", "hardstyle", "dnb", "break", "hyperpop",
        "ambient", "cinematic"}
FX = {"reverb-big", "reverb-small", "delay", "tape", "distort", "bitcrush", "chorus", "phaser",
      "flanger", "filter-sweep", "gate", "clean"}
DRUMS = {"trap", "drill", "break", "jump", "four", "halftime", "none"}
FIELDS = {"k", "a", "bpm", "modes", "tags", "drum", "fx", "mood", "w"}
MIN_ENTRIES = 900
MAX_BYTES = 350 * 1024
MAX_DUP_RATE = 0.02
CYR = re.compile(r"[Ѐ-ӿ]")
LAT = re.compile(r"[a-z]")

errors = []
warns = []


def err(msg):
    errors.append(msg)


def check_word_list(name, lst, allowed=None):
    if not isinstance(lst, list) or not lst:
        err(f"{name}: нужен непустой список")
        return
    for x in lst:
        if not isinstance(x, str) or not x.strip():
            err(f"{name}: пустая или не строка: {x!r}")
        elif x != x.strip().lower() or "  " in x:
            err(f"{name}: не нормализовано (нижний регистр, одиночные пробелы): {x!r}")
    dups = [x for x, c in Counter(lst).items() if c > 1]
    if dups:
        err(f"{name}: повторы внутри списка: {dups}")


def main(path):
    size = os.path.getsize(path)
    if size > MAX_BYTES:
        err(f"размер {size} байт > {MAX_BYTES} (350 КБ)")
    with open(path, encoding="utf-8") as fh:
        try:
            data = json.load(fh)
        except json.JSONDecodeError as e:
            print(f"ОШИБКА: не JSON: {e}")
            return 1

    if not isinstance(data, dict):
        err("корень должен быть объектом")
        data = {}
    if data.get("v") != 1:
        err("v должно быть 1")
    if data.get("axes") != AXES:
        err(f"axes должны быть ровно {AXES}")
    if set(data.keys()) - {"v", "axes", "stop", "mods", "entries"}:
        err(f"лишние верхние поля: {sorted(set(data.keys()) - {'v', 'axes', 'stop', 'mods', 'entries'})}")

    stop = data.get("stop")
    if not isinstance(stop, list) or len(stop) < 30:
        err("stop: нужен список стоп-слов (≥30)")
    else:
        check_word_list("stop", stop)
        if not any(CYR.search(s) for s in stop) or not any(LAT.search(s) for s in stop):
            err("stop: должны быть и RU, и EN слова")

    mods = data.get("mods")
    if not isinstance(mods, list) or len(mods) < 8:
        err("mods: нужен список модификаторов (≥8)")
    else:
        for i, m in enumerate(mods):
            if not isinstance(m, dict) or set(m) != {"k", "m"}:
                err(f"mods[{i}]: нужны поля k и m")
                continue
            check_word_list(f"mods[{i}].k", m["k"])
            if not isinstance(m["m"], (int, float)) or not (0.1 <= m["m"] <= 3):
                err(f"mods[{i}].m вне 0.1..3: {m['m']!r}")

    entries = data.get("entries")
    if not isinstance(entries, list):
        err("entries: должен быть список")
        entries = []
    if len(entries) < MIN_ENTRIES:
        err(f"entries: {len(entries)} < {MIN_ENTRIES}")

    key_count = Counter()
    total_keys = 0
    both = 0
    for i, e in enumerate(entries):
        tag = f"entries[{i}]"
        if not isinstance(e, dict):
            err(f"{tag}: не объект")
            continue
        extra = set(e) - FIELDS
        if extra:
            err(f"{tag}: лишние поля {sorted(extra)}")
        missing = {"k", "a", "tags"} - set(e)
        if missing:
            err(f"{tag}: нет полей {sorted(missing)}")
            continue
        k = e["k"]
        if not isinstance(k, list) or not (2 <= len(k) <= 6):
            err(f"{tag}: k — от 2 до 6 вариантов")
        else:
            check_word_list(f"{tag}.k", k)
            for x in k:
                key_count[x] += 1
            total_keys += len(k)
            if any(CYR.search(x) for x in k) and any(LAT.search(x) for x in k):
                both += 1
        a = e["a"]
        if not isinstance(a, dict):
            err(f"{tag}.a: нужен объект")
        else:
            for ax, v in a.items():
                if ax not in AXES:
                    err(f"{tag}.a: неизвестная ось {ax!r}")
                elif not isinstance(v, (int, float)) or not (0 <= v <= 1):
                    err(f"{tag}.a.{ax} вне 0..1: {v!r}")
        if "bpm" in e:
            b = e["bpm"]
            if not (isinstance(b, list) and len(b) == 2 and all(isinstance(x, int) for x in b)
                    and 40 <= b[0] <= b[1] <= 260):
                err(f"{tag}.bpm: [lo,hi] целые 40..260, lo<=hi: {b!r}")
        if "modes" in e:
            bad = set(e["modes"]) - MODES
            if bad or not e["modes"]:
                err(f"{tag}.modes: вне словаря или пусто: {sorted(bad)}")
        if "tags" in e:
            bad = set(e["tags"]) - TAGS
            if bad:
                err(f"{tag}.tags: вне словаря: {sorted(bad)}")
        if "fx" in e:
            bad = set(e["fx"]) - FX
            if bad:
                err(f"{tag}.fx: вне словаря: {sorted(bad)}")
        if "drum" in e and e["drum"] not in DRUMS:
            err(f"{tag}.drum: {e['drum']!r} не из {sorted(DRUMS)}")
        if "mood" in e:
            if not isinstance(e["mood"], list) or not all(isinstance(x, str) and x for x in e["mood"]):
                err(f"{tag}.mood: список строк")
        if "w" in e and not (isinstance(e["w"], (int, float)) and 0 < e["w"] <= 2):
            err(f"{tag}.w: 0 < w ≤ 2")

    dup_occ = sum(c - 1 for c in key_count.values() if c > 1)
    dup_keys = sum(1 for c in key_count.values() if c > 1)
    rate = dup_occ / total_keys if total_keys else 1.0
    if rate > MAX_DUP_RATE:
        err(f"повторы ключей {rate:.2%} > 2 %")
    cov = both / len(entries) if entries else 0.0
    if cov < 0.9:
        err(f"RU+EN: только {cov:.0%} записей с обоими языками (нужно ≥90 %)")

    print(f"записей: {len(entries)} (мин {MIN_ENTRIES})")
    print(f"ключей: {total_keys}, уникальных: {len(key_count)}")
    print(f"повторы ключей: {dup_keys} ключей, {dup_occ} лишних вхождений = {rate:.2%} (лимит 2 %)")
    print(f"RU+EN в записях: {cov:.0%}")
    print(f"размер: {size} байт ({size / 1024:.1f} КБ, лимит 350 КБ)")
    tag_use = Counter(t for e in entries if isinstance(e, dict) for t in e.get("tags", []))
    print(f"тегов задействовано: {len(tag_use)} из {len(TAGS)}")
    for w in warns:
        print("ВНИМАНИЕ:", w)
    for m in errors:
        print("ОШИБКА:", m)
    print("OK" if not errors else f"ИТОГ: ошибок {len(errors)}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else DEFAULT))
