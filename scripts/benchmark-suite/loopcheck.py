#!/usr/bin/env python3
"""Long-answer agent-style check: six coding tasks with thinking on, at the server's own default
sampling (no temperature/top_p sent), streamed. Records time to first token, decode rate, reasoning and
answer size, finish reason (length = hit the cap) and a loop score (share of repeated 8-word windows in
the reasoning). Runs the six one at a time, then all six at once (aggregate tok/s).
usage: loopcheck.py URL MODEL THINK_ON_JSON OUT_DIR [MAX_TOKENS]"""
import json, sys, time, threading, urllib.request

url, model, on, outdir = sys.argv[1], sys.argv[2], json.loads(sys.argv[3]), sys.argv[4]
MAX = int(sys.argv[5]) if len(sys.argv) > 5 else 32768
TASKS = [
    "Write a Python function that parses an ISO-8601 duration string like 'P3DT4H12M' into total seconds. "
    "Handle years/months by rejecting them with ValueError. Include 6 pytest tests.",
    "Implement an LRU cache class in Python with get/put in O(1) and a max size, without functools. "
    "Then write a short explanation of its complexity.",
    "Write a bash script that finds the 10 largest files under a directory given as $1, skipping .git "
    "directories, printing human-readable sizes. Handle paths with spaces.",
    "In TypeScript, write a debounce function with leading/trailing options and correct typing of the "
    "wrapped function's parameters, plus a cancel() method.",
    "Write a SQL query (PostgreSQL) that returns, per customer, their three most recent orders and the "
    "running total of order amounts, given tables customers(id,name) and orders(id,customer_id,amount,created_at).",
    "Find and fix the bug: def mean(xs): return sum(xs)/len(xs) if xs else 0 is used on a generator in "
    "production and returns 0 for non-empty input. Explain why and give a corrected version.",
]


def loop_score(text):
    w = text.split()
    grams = [" ".join(w[i:i + 8]) for i in range(0, max(0, len(w) - 8))]
    return round(1 - len(set(grams)) / len(grams), 3) if grams else 0.0


def run(i, task, results):
    body = {"model": model, "messages": [{"role": "user", "content": task}], "max_tokens": MAX,
            "stream": True, "stream_options": {"include_usage": True}, **on}
    req = urllib.request.Request(url.rstrip("/") + "/v1/chat/completions", json.dumps(body).encode(),
                                 {"Content-Type": "application/json"})
    t0 = time.time(); first = None; reasoning = []; content = []; usage = {}; finish = None; err = None
    try:
        with urllib.request.urlopen(req, timeout=3600) as r:
            for raw in r:
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data:") or line == "data: [DONE]":
                    continue
                d = json.loads(line[5:])
                if d.get("usage"):
                    usage = d["usage"]
                for c in d.get("choices") or []:
                    delta = c.get("delta") or {}
                    rc = delta.get("reasoning_content") or delta.get("reasoning") or ""
                    ct = delta.get("content") or ""
                    if (rc or ct) and first is None:
                        first = time.time()
                    reasoning.append(rc); content.append(ct)
                    finish = c.get("finish_reason") or finish
    except Exception as e:  # keep going; record the failure
        err = repr(e)
    t1 = time.time(); rtext = "".join(reasoning); ctext = "".join(content)
    ct = usage.get("completion_tokens") or 0
    results[i] = {"task": i, "error": err, "finish": finish, "completion_tokens": ct,
                  "reasoning_tokens": (usage.get("completion_tokens_details") or {}).get("reasoning_tokens"),
                  "reasoning_chars": len(rtext), "answer_chars": len(ctext),
                  "ttft_s": round(first - t0, 2) if first else None, "wall_s": round(t1 - t0, 1),
                  "decode_tps": round(ct / (t1 - first), 1) if first and t1 > first and ct else None,
                  "loop_score": loop_score(rtext), "answer_tail": ctext[-400:]}


out = {"max_tokens": MAX, "think_on": on}
for mode in ("sequential", "concurrent6"):
    res = [None] * len(TASKS); t0 = time.time()
    if mode == "sequential":
        for i, t in enumerate(TASKS):
            run(i, t, res)
    else:
        th = [threading.Thread(target=run, args=(i, t, res)) for i, t in enumerate(TASKS)]
        [x.start() for x in th]; [x.join() for x in th]
    wall = time.time() - t0; toks = sum(r["completion_tokens"] for r in res)
    out[mode] = {"wall_s": round(wall, 1), "total_tokens": toks, "aggregate_tps": round(toks / wall, 1),
                 "hit_cap": sum(r["finish"] == "length" for r in res),
                 "errors": sum(bool(r["error"]) for r in res), "max_loop_score": max(r["loop_score"] for r in res),
                 "runs": res}
    print(mode, {k: v for k, v in out[mode].items() if k != "runs"}, flush=True)
json.dump(out, open(outdir.rstrip("/") + "/loopcheck.json", "w"), indent=1)
