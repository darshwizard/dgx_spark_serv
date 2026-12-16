#!/usr/bin/env python3
"""Quick speculative-decoding check for picking a draft length: the six loopcheck coding tasks with
thinking OFF and a fixed 1536-token cap (so runs are short and comparable), one at a time, then
eight at once (tasks repeated). Reads vLLM's vllm:spec_decode_* counters before/after to report
mean accepted draft tokens per verify step (excluding the bonus token); null on other engines.
usage: specsweep.py URL MODEL THINK_OFF_JSON OUT_JSON"""
import json, re, sys, time, threading, urllib.request

# Same prompts as loopcheck.py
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

url, model, off, out = sys.argv[1].rstrip("/"), sys.argv[2], json.loads(sys.argv[3]), sys.argv[4]
MAX = 1536


def metrics():
    try:
        t = urllib.request.urlopen(url + "/metrics", timeout=10).read().decode()
    except Exception:
        return {}
    s = {}
    for k in ("vllm:spec_decode_num_drafts_total", "vllm:spec_decode_num_draft_tokens_total",
              "vllm:spec_decode_num_accepted_tokens_total"):
        s[k] = sum(float(v) for v in re.findall(r"^" + re.escape(k) + r"(?:\{[^}]*\})? ([0-9.e+]+)$", t, re.M))
    return s


def one(task, res, i):
    body = {"model": model, "messages": [{"role": "user", "content": task}], "max_tokens": MAX,
            "stream": True, "stream_options": {"include_usage": True}, **off}
    req = urllib.request.Request(url + "/v1/chat/completions", json.dumps(body).encode(),
                                 {"Content-Type": "application/json"})
    t0 = time.time(); first = None; usage = {}
    with urllib.request.urlopen(req, timeout=900) as r:
        for raw in r:
            line = raw.decode("utf-8", "replace").strip()
            if not line.startswith("data:") or line == "data: [DONE]":
                continue
            d = json.loads(line[5:])
            if d.get("usage"):
                usage = d["usage"]
            for c in d.get("choices") or []:
                dl = c.get("delta") or {}
                if first is None and (dl.get("content") or dl.get("reasoning_content") or dl.get("reasoning")):
                    first = time.time()
    t1 = time.time(); n = usage.get("completion_tokens", 0)
    res[i] = {"tokens": n, "wall": t1 - t0, "decode_tps": (n - 1) / (t1 - first) if first and t1 > first else None}


def phase(tasks):
    m0 = metrics(); res = [None] * len(tasks); t0 = time.time()
    th = [threading.Thread(target=one, args=(t, res, i)) for i, t in enumerate(tasks)]
    [x.start() for x in th]; [x.join() for x in th]
    wall = time.time() - t0; m1 = metrics()
    d = {k: m1.get(k, 0) - m0.get(k, 0) for k in m1}
    drafts = d.get("vllm:spec_decode_num_drafts_total", 0)
    acc = d.get("vllm:spec_decode_num_accepted_tokens_total", 0)
    return {"wall": round(wall, 1), "tokens": sum(r["tokens"] for r in res),
            "aggregate_tps": round(sum(r["tokens"] for r in res) / wall, 1),
            "median_decode_tps": round(sorted(r["decode_tps"] for r in res)[len(res) // 2], 1),
            "accepted_per_step": round(acc / drafts, 2) if drafts else None,
            "draft_acceptance": round(acc / d["vllm:spec_decode_num_draft_tokens_total"], 3) if drafts else None}


one(TASKS[0], [None], 0)  # warmup
seq = {"wall": 0, "tokens": 0}; per = []; m0 = metrics(); t0 = time.time()
for t in TASKS:
    r = phase([t]); per.append(r["median_decode_tps"]); seq["tokens"] += r["tokens"]
m1 = metrics(); drafts = m1.get("vllm:spec_decode_num_drafts_total", 0) - m0.get("vllm:spec_decode_num_drafts_total", 0)
acc = m1.get("vllm:spec_decode_num_accepted_tokens_total", 0) - m0.get("vllm:spec_decode_num_accepted_tokens_total", 0)
seq = {"wall": round(time.time() - t0, 1), "tokens": seq["tokens"], "median_decode_tps": sorted(per)[len(per) // 2],
       "accepted_per_step": round(acc / drafts, 2) if drafts else None}
conc = phase((TASKS + TASKS)[:8])
result = {"model": model, "max_tokens": MAX, "sequential": seq, "concurrent8": conc}
json.dump(result, open(out, "w"), indent=1)
print(json.dumps(result))
