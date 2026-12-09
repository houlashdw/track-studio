#!/usr/bin/env python3
"""Банк голосовых строк через ElevenLabs API (Voice Design, НЕ клон).
Ключ — только из env ELEVENLABS_API_KEY, нигде не печатается.
  python3 make_bank.py --lang ru --out out [--limit N] [--dry-run] [--model ID] [--pick 0]
"""
import argparse, base64, hashlib, json, os, re, sys, time
import urllib.request, urllib.error

API = "https://api.elevenlabs.io"
HERE = os.path.dirname(os.path.abspath(__file__))
MAX_CHARS = 12000          # жёсткий потолок файла строк
GUARD = 1.3                # запас по кредитам
DESIGN_RESERVE = 1000      # запас на превью дизайна (в доках стоимость не указана)
HALF = ("eleven_flash_v2_5", "eleven_turbo_v2_5")   # половинная цена за символ

DESC = {
 "ru": ("A young adult woman around 20 years old, an adult voice with no child qualities. Native Russian speaker "
        "with natural, clear Russian pronunciation. Younger, lighter and brighter than a typical adult voice, with just a slightly lower, soft husky tone, not deep. Confident, cool and relaxed rap "
        "delivery with tight, rhythmic articulation and a laid-back flow. Natural, human, slightly imperfect delivery with breaths and small pitch variations, like a real person and not a polished announcer or a synthetic voice. Dry, close-mic studio recording, no reverb, no background noise."),
 "en": ("A young adult woman in her mid-twenties, an adult voice with no teen or child qualities. Native American English "
        "speaker. Clear, slightly husky mid-range voice. Confident, cool and relaxed rap delivery with tight, rhythmic "
        "articulation and a laid-back flow. Natural, human, slightly imperfect delivery with breaths and small pitch variations, like a real person and not a polished announcer or a synthetic voice. Dry, close-mic studio recording, no reverb, no background noise."),
}
PREVIEW_TXT = {
 "ru": ("Ночь на проводах, город не спит. Неон по лужам тихо бежит. Я иду сквозь дым и холодный свет, мне до рассвета дела нет. "
        "Искра в ладони, и ветер молчит, пламя в груди мне громче звучит. Вперёд сквозь тьму, сквозь дождь и дым, я иду, и я не один."),
 "en": ("Midnight on the corner and the streetlights hum. Count the cars that pass me, wait for dawn to come. Phone is on a silent, "
        "I been living slow. Shadows on the pavement tell me where to go. Into the dark, into the dark, follow me, follow my heart."),
}


def log(*a):
    print(*a, flush=True)


class Eleven:
    def __init__(self, key):
        self.key = key

    def call(self, method, path, body=None, retries=4):
        data = json.dumps(body).encode() if body is not None else None
        for i in range(retries):
            req = urllib.request.Request(API + path, data=data, method=method,
                                         headers={"xi-api-key": self.key, "Content-Type": "application/json",
                                                  "Accept": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=180) as r:
                    return json.loads(r.read().decode() or "{}"), dict(r.headers)
            except urllib.error.HTTPError as e:
                txt = e.read().decode("utf8", "replace")[:300].replace(self.key, "***")
                if e.code in (401, 402, 403, 422):
                    raise SystemExit(f"HTTP {e.code} {path.split('?')[0]}: {txt}")
                if e.code in (409, 429, 500, 502, 503, 504) and i < retries - 1:
                    time.sleep(3 * (i + 1) ** 2); continue
                raise SystemExit(f"HTTP {e.code} {path.split('?')[0]}: {txt}")
            except (urllib.error.URLError, TimeoutError, OSError) as e:
                if i < retries - 1:
                    time.sleep(3 * (i + 1)); continue
                raise SystemExit(f"сеть: {type(e).__name__}")

    def sub(self):
        return self.call("GET", "/v1/user/subscription")[0]


def parse(path):
    """-> список блоков {id, kind, text}"""
    txt = open(path, encoding="utf8").read()
    parts = re.split(r"^=== (.+?) ===\s*$", txt, flags=re.M)
    out = []
    for h, body in zip(parts[1::2], parts[2::2]):
        lines = [l.strip() for l in body.strip().splitlines() if l.strip()]
        m = re.match(r"(VERSE|HOOK)\s+(\d+)", h)
        if m:
            out.append({"id": f"{m[1].lower()}{int(m[2]):02d}", "kind": m[1].lower(), "text": "\n".join(lines)})
        elif h.startswith("ADLIB"):
            for i, l in enumerate(lines, 1):
                out.append({"id": f"adlib{i:02d}", "kind": "adlib", "text": l})
    return out


def credits(text, model):
    return len(text) * (0.5 if model in HALF else 1.0)


def seed_of(bid):
    return int(hashlib.sha256(bid.encode()).hexdigest()[:8], 16)


def get_voice(el, a, out):
    vf = os.path.join(out, "voice.json")
    if a.voice_id:
        return a.voice_id
    if os.path.exists(vf):
        return json.load(open(vf))["voice_id"]
    name = f"TS-{a.lang.upper()}-A"
    log(f"дизайн голоса {name} (превью {a.previews})")
    body = {"voice_description": DESC[a.lang], "text": PREVIEW_TXT[a.lang], "model_id": "eleven_multilingual_ttv_v2",
            "guidance_scale": 5}
    prevs, txt = [], None
    if a.gen_id:
        prevs = [{"generated_voice_id": a.gen_id}]
    for i in range(0 if a.gen_id else a.previews):     # каждое обращение даёт набор превью; берём первое, остальное сохраняем для прослушивания
        r, _ = el.call("POST", "/v1/text-to-voice/design?output_format=mp3_44100_128", body | {"seed": 1000 + i})
        for p in r.get("previews", []):
            prevs.append(p)
        if len(prevs) >= a.previews:
            break
    prevs = prevs[:a.previews]
    if not prevs:
        raise SystemExit("превью не получены")
    os.makedirs(out, exist_ok=True)
    for i, p in enumerate(prevs):
        if "audio_base_64" in p:
            open(os.path.join(out, f"preview_{i}.mp3"), "wb").write(base64.b64decode(p["audio_base_64"]))
    json.dump([p["generated_voice_id"] for p in prevs], open(os.path.join(out, "previews.json"), "w"))
    if a.design_only:
        log("design-only: превью сохранены, голос не создан"); return None
    pick = min(a.pick, len(prevs) - 1)
    r, _ = el.call("POST", "/v1/text-to-voice", {"voice_name": name, "voice_description": DESC[a.lang],
                                                  "generated_voice_id": prevs[pick]["generated_voice_id"],
                                                  "labels": {"project": "track-studio", "type": "designed"}})
    vid = r["voice_id"]
    json.dump({"voice_id": vid, "name": name, "pick": pick, "previews": [p.get("duration_secs") for p in prevs]},
              open(vf, "w"), indent=1)
    log(f"голос создан: {vid} (превью #{pick})")
    return vid


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lang", default="ru", choices=["ru", "en"])
    ap.add_argument("--lines")
    ap.add_argument("--out", default="out")
    ap.add_argument("--limit", type=int, default=0, help="только первые N блоков (после идемпотентного пропуска)")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--model", default=os.environ.get("EL_MODEL", "eleven_multilingual_v2"))
    ap.add_argument("--previews", type=int, default=3)
    ap.add_argument("--pick", type=int, default=0)
    ap.add_argument("--voice-id", default="")
    ap.add_argument("--stab", type=float, default=0.35)
    ap.add_argument("--style", type=float, default=0.4)
    ap.add_argument("--variants", type=int, default=1, help="N озвучек блока с seed_of(id)+k, файлы <id>_v<k>")
    ap.add_argument("--gen-id", default="", help="generated_voice_id выбранного превью (создать голос из него)")
    ap.add_argument("--design-only", action="store_true", help="только превью (+previews.json), голос не создаётся")
    a = ap.parse_args()
    a.previews = max(1, min(3, a.previews))

    key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    lines = a.lines or os.path.join(HERE, f"lines_{a.lang}.txt")
    blocks = parse(lines)
    a.variants = max(1, min(10, a.variants))
    if a.variants > 1:
        blocks = [b | {"id": f"{b['id']}_v{k}", "base": b["id"], "k": k} for b in blocks for k in range(a.variants)]
    total_chars = sum(len(b["text"]) for b in blocks)
    if total_chars > MAX_CHARS:
        raise SystemExit(f"в файле строк {total_chars} символов > {MAX_CHARS}")
    os.makedirs(a.out, exist_ok=True)
    todo = [b for b in blocks if not (os.path.exists(os.path.join(a.out, b["id"] + ".mp3"))
                                      and os.path.exists(os.path.join(a.out, b["id"] + ".json")))]
    if a.limit:
        todo = todo[:a.limit]
    need = sum(credits(b["text"], a.model) for b in todo)
    plan = {"lang": a.lang, "model": a.model, "variants": a.variants, "blocks_total": len(blocks), "blocks_todo": len(todo),
            "chars_total": total_chars, "credits_needed": need, "with_guard": round(need * GUARD)}
    log("план:", json.dumps(plan, ensure_ascii=False))

    sub = None
    if key:
        try:
            el = Eleven(key); sub = el.sub()
            left = sub["character_limit"] - sub["character_count"]
            plan["credits_left"] = left; plan["tier"] = sub.get("tier")
            log(f"подписка: тариф {sub.get('tier')}, осталось {left} из {sub['character_limit']}")
        except SystemExit as e:
            if not a.dry_run:
                raise
            log("предупреждение (dry-run, продолжаем):", e)
    elif not a.dry_run:
        raise SystemExit("нет ELEVENLABS_API_KEY")
    json.dump(plan, open(os.path.join(a.out, "plan.json"), "w"), indent=1, ensure_ascii=False)
    if a.dry_run:
        log("dry-run: TTS не вызывался, кредиты не тратились"); return
    if not todo:
        log("всё уже сделано"); return
    left = sub["character_limit"] - sub["character_count"]
    voice_new = not (a.voice_id or os.path.exists(os.path.join(a.out, "voice.json")))
    need_all = need * GUARD + (DESIGN_RESERVE if voice_new else 0)
    if left < need_all:
        raise SystemExit(f"мало кредитов: осталось {left}, нужно с запасом {round(need_all)}")

    vid = get_voice(el, a, a.out)
    if vid is None:
        return
    mf = os.path.join(a.out, "manifest.json")
    man = json.load(open(mf)) if os.path.exists(mf) else {"voice_id": vid, "model": a.model, "blocks": {}}
    man["voice_id"] = vid
    settings = {"stability": a.stab, "similarity_boost": 0.75, "style": a.style, "speed": 1.0, "use_speaker_boost": True}
    for n, b in enumerate(todo, 1):
        body = {"text": b["text"], "model_id": a.model, "voice_settings": settings, "seed": seed_of(b.get("base", b["id"])) + b.get("k", 0)}
        if not a.model.startswith("eleven_multilingual_v2"):   # у multilingual_v2 language_code не поддерживается
            body["language_code"] = a.lang
        r, h = el.call("POST", f"/v1/text-to-speech/{vid}/with-timestamps?output_format=mp3_44100_128", body)
        open(os.path.join(a.out, b["id"] + ".mp3"), "wb").write(base64.b64decode(r["audio_base64"]))
        json.dump({"alignment": r.get("alignment"), "normalized_alignment": r.get("normalized_alignment")},
                  open(os.path.join(a.out, b["id"] + ".json"), "w"), ensure_ascii=False)
        cost = {k.lower(): v for k, v in h.items()}.get("character-cost")
        man["blocks"][b["id"]] = {"kind": b["kind"], "text": b["text"], "chars": len(b["text"]),
                                  "credits_header": cost, "credits_est": credits(b["text"], a.model)}
        json.dump(man, open(mf, "w"), indent=1, ensure_ascii=False)
        log(f"[{n}/{len(todo)}] {b['id']} {len(b['text'])} симв., кредитов по заголовку: {cost}")
        time.sleep(0.4)
    try:
        s2 = el.sub(); man["credits_used_run"] = s2["character_count"] - sub["character_count"]
        man["credits_left"] = s2["character_limit"] - s2["character_count"]
        json.dump(man, open(mf, "w"), indent=1, ensure_ascii=False)
        log(f"израсходовано {man['credits_used_run']}, осталось {man['credits_left']}")
    except SystemExit:
        pass


if __name__ == "__main__":
    main()
