#!/usr/bin/env python3
"""Пробный запуск Google Lyria. Бэкенды: openrouter (по умолчанию; только :free модели, ключ OPENROUTER_API_KEY)
и gemini (GEMINI_API_KEY). Ключи только из env, в логи не пишутся.
python3 tools/lyria_gen.py --out DIR --prompts "a|b" [--backend openrouter|gemini] [--models m1,m2,m3] [--n 1]
OpenRouter: /api/v1/chat/completions, modalities ["text","audio"], audio {format}, stream=true обязателен;
аудио приходит кусками base64 в choices[].delta.audio.data (по документации OpenRouter Audio).
Пишет DIR/lyria_<i>.mp3, lyria_<i>.txt, report.json (статусы/ошибки без ключа). Не более 2 промптов за запуск."""
import argparse, base64, json, os, sys, time, urllib.request, urllib.error

KEY = os.environ.get("GEMINI_API_KEY", "")
URL = "https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent"
MAX_SONGS = 2

def scrub(s):
    return s.replace(KEY, "***") if KEY else s

OR_URL = "https://openrouter.ai/api/v1/chat/completions"
OR_KEY = os.environ.get("OPENROUTER_API_KEY", "")
OR_DEFAULT = "google/lyria-3-pro-preview:free"
PAID_OK = {"google/lyria-3-pro-preview"}  # платно, $0.08/песня; только по явному ALLOW_PAID=1

def scrub(s, _s=scrub):
    s = _s(s)
    return s.replace(OR_KEY, "***") if OR_KEY else s

def call_or(model, prompt, fmt="mp3"):
    """-> (status, {'audio': bytes, 'text': str, 'chunks': n} | str ошибки, sec)"""
    body = {"model": model, "stream": True, "modalities": ["text", "audio"],
            "messages": [{"role": "user", "content": prompt}]}
    if fmt: body["audio"] = {"format": fmt}
    req = urllib.request.Request(OR_URL, data=json.dumps(body).encode(), method="POST",
        headers={"Authorization": "Bearer " + OR_KEY, "Content-Type": "application/json",
                 "HTTP-Referer": "https://github.com/houlashdw/track-studio", "X-Title": "Track Studio"})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=900) as r:
            audio, text, n, err = bytearray(), [], 0, None
            for raw in r:
                line = raw.decode("utf8", "replace").strip()
                if not line.startswith("data:"): continue
                d = line[5:].strip()
                if d == "[DONE]": break
                try: js = json.loads(d)
                except Exception: continue
                if js.get("error"): err = scrub(json.dumps(js["error"]))[:800]; continue
                for ch in js.get("choices", []):
                    dl = ch.get("delta") or ch.get("message") or {}
                    a = dl.get("audio") or {}
                    if a.get("data"): audio += base64.b64decode(a["data"]); n += 1
                    if a.get("transcript"): text.append(a["transcript"])
                    if isinstance(dl.get("content"), str): text.append(dl["content"])
            if err and not audio: return 200, err, time.time() - t0
            return r.status, {"audio": bytes(audio), "text": "".join(text), "chunks": n}, time.time() - t0
    except urllib.error.HTTPError as e:
        return e.code, scrub(e.read().decode("utf8", "replace"))[:1500], time.time() - t0
    except Exception as e:
        return 0, scrub(repr(e))[:500], time.time() - t0

def sniff(b):
    if b[:4] == b"RIFF": return "wav"
    if b[:4] == b"fLaC": return "flac"
    if b[:4] == b"OggS": return "ogg"
    return "mp3"

def run_or(a, prompts, models):
    rep = {"backend": "openrouter", "songs": []}
    paid_ok = os.environ.get("ALLOW_PAID") == "1"
    for m in models:
        if m.endswith(":free"): continue
        if paid_ok and m in PAID_OK and len(models) == 1: continue
        sys.exit("только :free модели (платная — только ALLOW_PAID=1 и одна модель из %s): %s" % (sorted(PAID_OK), m))
    for i, p in enumerate(prompts):
        s = {"i": i, "prompt_len": len(p), "attempts": [], "ok": False}
        for m in models:
            retried = False
            fmt = "mp3"
            while True:
                st, js, dt = call_or(m, p, fmt)
                att = {"model": m, "status": st, "sec": round(dt, 1), "fmt": fmt}
                if st == 429 and not retried:
                    retried = True; att["error"] = "429, повтор через 60 с"; s["attempts"].append(att)
                    print("lyria", i, m, 429, "retry", flush=True); time.sleep(60); continue
                if st == 400 and fmt:  # формат не принят — один раз без audio-параметра
                    att["error"] = js if isinstance(js, str) else "400"; s["attempts"].append(att); fmt = None; continue
                break
            if st == 200 and isinstance(js, dict) and js["audio"]:
                ext = sniff(js["audio"])
                fn = os.path.join(a.out, "lyria_%d.%s" % (i, ext))
                open(fn, "wb").write(js["audio"])
                open(os.path.join(a.out, "lyria_%d.txt" % i), "w").write(js["text"])
                att.update(bytes=len(js["audio"]), chunks=js["chunks"], text_chars=len(js["text"]), ext=ext)
                s.update(ok=True, model=m, file=os.path.basename(fn)); s["attempts"].append(att); break
            att["error"] = js if isinstance(js, str) else "200 без аудио (текст %d симв.)" % len(js["text"])
            s["attempts"].append(att)
            print("lyria", i, m, st, flush=True)
        rep["songs"].append(s)
    return rep

def call(model, prompt):
    body = {"contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseModalities": ["AUDIO", "TEXT"]}}
    req = urllib.request.Request(URL % model, data=json.dumps(body).encode(), method="POST",
                                 headers={"x-goog-api-key": KEY, "Content-Type": "application/json"})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            return r.status, json.loads(r.read()), time.time() - t0
    except urllib.error.HTTPError as e:
        return e.code, scrub(e.read().decode("utf8", "replace"))[:1500], time.time() - t0
    except Exception as e:
        return 0, scrub(repr(e))[:500], time.time() - t0

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True); ap.add_argument("--prompts", default="")
    ap.add_argument("--prompt-file", default="")  # весь промпт (стиль + текст) одной песней; файл расшифрован в workflow
    ap.add_argument("--backend", default="openrouter", choices=["openrouter", "gemini"])
    ap.add_argument("--models", default="")
    ap.add_argument("--n", type=int, default=1)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    present = bool(OR_KEY if a.backend == "openrouter" else KEY)
    print("key_present:", present, flush=True)
    if not present:
        json.dump({"backend": a.backend, "key_present": False, "songs": []},
                  open(os.path.join(a.out, "report.json"), "w"), indent=1)
        sys.exit("нет ключа для " + a.backend)
    prompts = [p.strip() for p in a.prompts.split("|") if p.strip()][:MAX_SONGS]
    if a.prompt_file: prompts = [open(a.prompt_file, encoding="utf8").read().strip()]
    if not prompts: sys.exit("нет промпта")
    prompts = (prompts * max(1, a.n))[:MAX_SONGS]
    models = [m.strip() for m in a.models.split(",") if m.strip()]
    if a.backend == "openrouter":
        rep = run_or(a, prompts, models or [OR_DEFAULT]); rep["key_present"] = True
        json.dump(rep, open(os.path.join(a.out, "report.json"), "w"), ensure_ascii=False, indent=1)
        print(json.dumps([{k: x[k] for k in ("i", "ok", "model") if k in x} for x in rep["songs"]])); return
    models = models or ["lyria-3-pro-preview", "lyria-3.5", "lyria-3-clip-preview"]
    rep = {"backend": "gemini", "key_present": True, "songs": []}
    for i, p in enumerate(prompts):
        s = {"i": i, "prompt_len": len(p), "attempts": [], "ok": False}
        for m in models:
            st, js, dt = call(m, p)
            att = {"model": m, "status": st, "sec": round(dt, 1)}
            if st == 200 and isinstance(js, dict):
                texts, audio, mime = [], None, None
                for c in js.get("candidates", []):
                    for part in c.get("content", {}).get("parts", []):
                        if "text" in part: texts.append(part["text"])
                        d = part.get("inlineData") or part.get("inline_data")
                        if d and d.get("data"): audio, mime = d["data"], d.get("mimeType") or d.get("mime_type")
                if audio:
                    ext = "wav" if mime and "wav" in mime else "mp3"
                    fn = os.path.join(a.out, "lyria_%d.%s" % (i, ext))
                    open(fn, "wb").write(base64.b64decode(audio))
                    open(os.path.join(a.out, "lyria_%d.txt" % i), "w").write("\n\n".join(texts))
                    att.update(mime=mime, bytes=os.path.getsize(fn), text_chars=sum(map(len, texts)),
                               usage=js.get("usageMetadata"))
                    s.update(ok=True, model=m, file=os.path.basename(fn)); s["attempts"].append(att); break
                att["error"] = "200 без аудио: " + scrub(json.dumps(js)[:800])
            else:
                att["error"] = js if isinstance(js, str) else scrub(json.dumps(js)[:800])
            s["attempts"].append(att)
            print("lyria", i, m, st, flush=True)
        rep["songs"].append(s)
    json.dump(rep, open(os.path.join(a.out, "report.json"), "w"), ensure_ascii=False, indent=1)
    print(json.dumps([{k: x[k] for k in ("i", "ok", "model") if k in x} for x in rep["songs"]]))

if __name__ == "__main__":
    main()
