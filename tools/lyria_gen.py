#!/usr/bin/env python3
"""Пробный запуск Google Lyria через Gemini API. Ключ — только из env GEMINI_API_KEY (в логи не пишется).
python3 tools/lyria_gen.py --out DIR --prompts "a|b" [--models m1,m2,m3] [--n 1]
Пишет DIR/lyria_<i>.mp3, lyria_<i>.txt, report.json (статусы/ошибки без ключа). Не более 2 промптов за запуск."""
import argparse, base64, json, os, sys, time, urllib.request, urllib.error

KEY = os.environ.get("GEMINI_API_KEY", "")
URL = "https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent"
MAX_SONGS = 2

def scrub(s):
    return s.replace(KEY, "***") if KEY else s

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
    ap.add_argument("--out", required=True); ap.add_argument("--prompts", required=True)
    ap.add_argument("--models", default="lyria-3-pro-preview,lyria-3.5,lyria-3-clip-preview")
    ap.add_argument("--n", type=int, default=1)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    if not KEY: sys.exit("нет GEMINI_API_KEY")
    prompts = [p.strip() for p in a.prompts.split("|") if p.strip()][:MAX_SONGS]
    prompts = (prompts * max(1, a.n))[:MAX_SONGS]
    models = [m.strip() for m in a.models.split(",") if m.strip()]
    rep = {"songs": []}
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
