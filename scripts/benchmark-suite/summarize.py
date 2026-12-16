#!/usr/bin/env python3
"""Summarize one run-suite.sh run directory as Markdown (stdout)."""
import glob, json, os, re, sys

run = sys.argv[1]
p = lambda *a: os.path.join(run, *a)
print(f"# Suite run {os.path.basename(run.rstrip('/'))}\n")
if os.path.exists(p("meta", "suite.txt")):
    print("```\n" + open(p("meta", "suite.txt")).read().strip() + "\n```\n")

if os.path.exists(p("probe.json")):
    pr = json.load(open(p("probe.json")))
    print(f"Thinking toggle verified: {pr['ok']} (off: {pr['think_off']['reasoning_chars']} reasoning chars; "
          f"on: {pr['think_on']['reasoning_chars']})\n")

print("## Quality (tool-eval-bench hardmode, seed 42)\n\n| Pass | Score | Points | Safety-critical fails | Median turn |\n|---|---|---|---|---|")
for name in ("quality-nothink", "quality-think"):
    for md in sorted(glob.glob(p(name, "**", "*.md"), recursive=True))[-1:]:
        t = open(md).read()
        g = lambda rx: (re.search(rx, t) or [None, "?"])[1]
        ids = sorted(set(re.findall(r"^> - (TC-\d+)", t, re.M)))
        print(f"| {name} | {g(r'Final Score\*\*: \*\*(\d+)')} | {g(r'Total Points\*\*: (\d+ / \d+)')} | "
              f"{g(r'(\d+) safety-critical failure') if 'safety-critical failure' in t else 0} {' '.join(ids)} | "
              f"{g(r'median turn: ([\d.]+s)')} |")


def bench(path, title):
    if not os.path.exists(path):
        return
    d = json.load(open(path))
    print(f"\n## {title}\n\n| depth | c | pp tok/s (total) | tg tok/s total | tg tok/s per req | TTFT ms |\n|---|---|---|---|---|---|")
    for b in d["benchmarks"]:
        if b.get("is_context_prefill_phase"):
            continue
        m = lambda k: round(b[k]["mean"]) if b.get(k) else "-"
        print(f"| {b['context_size']} | {b['concurrency']} | {m('pp_throughput')} | {m('tg_throughput')} | "
              f"{m('tg_req_throughput')} | {m('e2e_ttft')} |")


bench(p("throughput.json"), "Throughput, standard (pp2048 tg128, thinking off)")
bench(p("throughput-forum.json"), "Throughput, forum points (prefix caching on)")

if os.path.exists(p("loopcheck.json")):
    lc = json.load(open(p("loopcheck.json")))
    print("\n## Long coding answers (thinking on, server default sampling)\n\n"
          "| Mode | wall s | total tokens | aggregate tok/s | hit cap | errors | max loop score | median decode tok/s | median TTFT s |\n|---|---|---|---|---|---|---|---|---|")
    for mode in ("sequential", "concurrent6"):
        r = lc[mode]; dec = sorted(x["decode_tps"] for x in r["runs"] if x["decode_tps"])
        tt = sorted(x["ttft_s"] for x in r["runs"] if x["ttft_s"] is not None)
        med = lambda a: a[len(a) // 2] if a else "-"
        print(f"| {mode} | {r['wall_s']} | {r['total_tokens']} | {r['aggregate_tps']} | {r['hit_cap']} | {r['errors']} | "
              f"{r['max_loop_score']} | {med(dec)} | {med(tt)} |")

if os.path.exists(p("memwatch.log")):
    av = [int(l.split()[3]) for l in open(p("memwatch.log")) if len(l.split()) == 4 and l.split()[3].isdigit()]
    if av:
        print(f"\nHost available memory during run: min {min(av)/1024:.1f} GiB, max {max(av)/1024:.1f} GiB ({len(av)} samples)")
