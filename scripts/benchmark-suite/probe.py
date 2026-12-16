#!/usr/bin/env python3
"""Thinking-control probe: checks that the think-off and think-on request bodies the suite
will use really switch reasoning off and on for this server. Writes probe.json.
usage: probe.py URL MODEL THINK_OFF_JSON THINK_ON_JSON OUT"""
import json, sys, time, urllib.request

url, model, off, on, out = sys.argv[1], sys.argv[2], json.loads(sys.argv[3]), json.loads(sys.argv[4]), sys.argv[5]
PROMPT = "Is 1001 prime? Answer in one sentence."


def ask(extra):
    body = {"model": model, "messages": [{"role": "user", "content": PROMPT}], "max_tokens": 4000,
            "temperature": 0, "seed": 42, **extra}
    t = time.time()
    req = urllib.request.Request(url.rstrip("/") + "/v1/chat/completions", json.dumps(body).encode(),
                                 {"Content-Type": "application/json"})
    r = json.load(urllib.request.urlopen(req, timeout=600))
    m = r["choices"][0]["message"]
    reasoning = m.get("reasoning_content") or m.get("reasoning") or ""
    u = r.get("usage", {})
    rt = (u.get("completion_tokens_details") or {}).get("reasoning_tokens")
    return {"extra": extra, "seconds": round(time.time() - t, 2), "finish": r["choices"][0]["finish_reason"],
            "completion_tokens": u.get("completion_tokens"), "reasoning_tokens": rt,
            "reasoning_chars": len(reasoning), "content": (m.get("content") or "")[:300],
            "think_tag_in_content": "<think>" in (m.get("content") or "")}


res = {"think_off": ask(off), "think_on": ask(on)}
off_r, on_r = res["think_off"], res["think_on"]
res["ok"] = (off_r["reasoning_chars"] == 0 and not off_r["think_tag_in_content"] and on_r["reasoning_chars"] > 0)
json.dump(res, open(out, "w"), indent=1)
print(json.dumps({k: (v if k == "ok" else {x: v[x] for x in ("reasoning_chars", "completion_tokens", "finish")})
                  for k, v in res.items()}))
sys.exit(0 if res["ok"] else 3)
