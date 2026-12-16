#!/usr/bin/env python3
"""Paired clock-profile throughput matrix for the README speed/energy/heat table (2026-12-16).

Same protocol as the November campaign rows: llama-benchy pp2048, exactly 128 generated tokens,
depth 0/4096/8192, concurrency 1/2/4, 3 measured runs + 1 warmup per shape, thinking off, one
server kept loaded, passes Normal -> Limited -> Limited -> Normal. Limited = clock_profile.py
GPU ceiling 1,800 MHz + CPU ceilings 60% of hardware max, applied on EVERY host serving the model.
Energy = trapezoidal integration of nvidia-smi power.draw (GPU-reported, summed over hosts) over
the matrix only; peak = hottest ACPI thermal zone over hosts during the matrix.

usage: paired_matrix.py OUT URL MODEL TOKENIZER --hosts local[,SSH_TARGET...] [--passes N,L,L,N]
"""
import argparse, datetime as dt, json, os, statistics, subprocess, sys, threading, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
RDIR = "local-ai/readme-tables-20261216"          # same relative path on remote hosts
VENV = Path.home() / "local-ai/benchmark-tools/venv/bin/python"
BOOK = "https://gutenberg.pglaf.org/1/6/6/1661/1661-0.txt"
STOP_C = 92.0


def sh(host, cmd, check=True, timeout=120):
    args = ["bash", "-c", cmd] if host == "local" else ["ssh", "-n", "-o", "BatchMode=yes", host, cmd]
    p = subprocess.run(args, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
    if check and p.returncode:
        raise RuntimeError(f"{host}: {cmd}\n{p.stdout}\n{p.stderr}")
    return p.stdout


def hdir(host):
    return str(HERE) if host == "local" else f"$HOME/{RDIR}"


def log(out, ev, **kw):
    kw.update(event=ev, epoch=time.time(), utc=dt.datetime.now(dt.timezone.utc).isoformat())
    with open(out / "events.jsonl", "a") as f: f.write(json.dumps(kw) + "\n")
    print(json.dumps(kw), flush=True)


def hottest(host):
    t = sh(host, "cat /sys/class/thermal/thermal_zone*/temp", check=False, timeout=20).split()
    return max((int(x) / 1000 for x in t if x.lstrip("-").isdigit()), default=0.0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out"); ap.add_argument("url"); ap.add_argument("model"); ap.add_argument("tok")
    ap.add_argument("--hosts", default="local"); ap.add_argument("--passes", default="N,L,L,N")
    ap.add_argument("--settle", type=int, default=90)
    ap.add_argument("--seed-base", type=int, default=1000, help="numpy seed = base + pass number; use a new base per run")
    ap.add_argument("--warmup-s", type=int, default=0, help="untimed warm-up load before pass 1 (llama-benchy, discarded)")
    ap.add_argument("--quick", action="store_true", help="smoke test: depth 0, c1/c4, 1 run, no warmup")
    a = ap.parse_args()
    out = Path(a.out); out.mkdir(parents=True, exist_ok=False)
    hosts = a.hosts.split(","); passes = a.passes.split(",")
    stamp = out.name
    # telemetry on every host
    for h in hosts:
        if h == "local":
            subprocess.Popen(["python3", "telemetry.py", "--out", f"tel-{stamp}-local", "--duration", "40000", "--interval", "1",
                              "--label", stamp], cwd=HERE, stdout=open(HERE / f"tel-{stamp}.log", "w"),
                             stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
            continue
        sh(h, f"cd {hdir(h)} && (python3 telemetry.py --out tel-{stamp}-{h.replace('.', '_')} --duration 40000 "
              f"--interval 1 --label {stamp} > tel-{stamp}.log 2>&1 < /dev/null &)")
    log(out, "telemetry_started", hosts=hosts)
    applied = []

    def restore_all():
        for h, st in list(applied):
            try: sh(h, f"cd {hdir(h)} && sudo python3 clock_profile.py restore --state {st}")
            except Exception as e: log(out, "restore_error", host=h, error=str(e)[:400])
            applied.remove((h, st))
    abort = {"why": None}
    if a.warmup_s:
        log(out, "warmup_start")
        t_end = time.time() + a.warmup_s; k = 0
        while time.time() < t_end:
            k += 1
            subprocess.run([str(VENV), "-c", f"import numpy as np;np.random.seed({a.seed_base + 500 + k});from llama_benchy.__main__ import main;main()",
                            "--base-url", a.url.rstrip("/") + "/v1", "--model", a.model, "--tokenizer", a.tok, "--book-url", BOOK,
                            "--pp", "2048", "--tg", "128", "--exact-tg", "--depth", "0", "4096", "--concurrency", "1", "4",
                            "--runs", "1", "--warmup-runs", "0", "--extra-body", 'chat_template_kwargs={"enable_thinking":false}',
                            "--format", "json"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        log(out, "warmup_end", rounds=k)
    try:
        for i, prof in enumerate(passes, 1):
            if prof == "L":
                for h in hosts:
                    st = f"state-{stamp}-p{i}.json"
                    sh(h, f"cd {hdir(h)} && sudo python3 clock_profile.py apply --state {st} --gpu-default-baseline "
                          f"--gpu-max-mhz 1800 --cpu-max-fraction 0.6")
                    applied.append((h, st))
            time.sleep(a.settle)
            log(out, "profile_ready", seq=i, profile=prof,
                gpu_lock={h: sh(h, "nvidia-smi --query-gpu=clocks.max.sm,clocks.sm --format=csv,noheader", check=False) for h in hosts})
            res = out / f"pass{i}-{prof}.json"
            cmd = [str(VENV), "-c", f"import numpy as np;np.random.seed({a.seed_base + i});from llama_benchy.__main__ import main;main()",
                   "--base-url", a.url.rstrip("/") + "/v1", "--model", a.model, "--tokenizer", a.tok, "--book-url", BOOK,
                   "--pp", "2048", "--tg", "128", "--exact-tg", *(["--depth", "0", "--concurrency", "1", "4", "--runs", "1", "--warmup-runs", "0"] if a.quick else
                     ["--depth", "0", "4096", "8192", "--concurrency", "1", "2", "4", "--runs", "3", "--warmup-runs", "1"]), "--extra-body", "seed=42",
                   "--extra-body", 'chat_template_kwargs={"enable_thinking":false}', "--format", "json", "--save-result", str(res)]
            log(out, "workload_start", label=f"p{i}", seq=i, profile=prof)
            proc = subprocess.Popen(cmd, stdout=open(out / f"pass{i}.log", "w"), stderr=subprocess.STDOUT)
            peak = 0.0
            while proc.poll() is None:
                time.sleep(10)
                t = max(hottest(h) for h in hosts); peak = max(peak, t)
                if t >= STOP_C:
                    proc.kill(); abort["why"] = f"thermal {t} C"; break
            log(out, "workload_end", label=f"p{i}", seq=i, profile=prof, rc=proc.returncode, polled_peak_c=peak)
            if abort["why"] or proc.returncode:
                abort["why"] = abort["why"] or f"llama-benchy rc {proc.returncode}"; break
            restore_all()
            log(out, "profile_restored", seq=i)
    finally:
        restore_all()
        for h in hosts:
            sh(h, f"pkill -TERM -f '[t]elemetry.py --out tel-{stamp}'", check=False)
        log(out, "done", abort=abort["why"])
    time.sleep(5)
    for h in hosts:   # bring telemetry back
        d = f"tel-{stamp}-{h.replace('.', '_')}"
        if h == "local": subprocess.run(["cp", "-r", str(HERE / d), str(out / d)])
        else: subprocess.run(["scp", "-q", "-r", f"{h}:{RDIR}/{d}", str(out / d)])
    analyze(out, hosts)


def epoch(iso):
    return dt.datetime.fromisoformat(iso).timestamp()


def analyze(out, hosts):
    ev = [json.loads(l) for l in open(out / "events.jsonl")]
    tel = {}
    for h in hosts:
        f = out / f"tel-{out.name}-{h.replace('.', '_')}" / "sensors.jsonl"
        tel[h] = sorted((epoch(r["utc"]), r) for r in map(json.loads, open(f)))
    starts = {e["label"]: e for e in ev if e["event"] == "workload_start"}
    rows = []
    for e in ev:
        if e["event"] != "workload_end" or e.get("rc"): continue
        s = starts[e["label"]]; lo, hi = s["epoch"], e["epoch"]
        kj = 0.0; peak = 0.0; cov = []
        for h in hosts:
            en = c = 0.0; pts = tel[h]
            for (x, ra), (y, rb) in zip(pts, pts[1:]):
                l2, h2 = max(lo, x), min(hi, y)
                if h2 <= l2 or y - x > 2.5: continue
                p = sum(g.get("power.draw") or 0 for g in ra["gpus"]); q = sum(g.get("power.draw") or 0 for g in rb["gpus"])
                u = p + (q - p) * (l2 - x) / (y - x); v = p + (q - p) * (h2 - x) / (y - x)
                en += (u + v) / 2 * (h2 - l2); c += h2 - l2
            kj += en / 1000; cov.append(c / (hi - lo))
            for x, r in pts:
                if lo <= x <= hi:
                    peak = max([peak] + [z["celsius"] for z in r["thermal_zones"] if z.get("celsius") is not None])
        b = json.load(open(out / f"pass{s['seq']}-{s['profile']}.json"))["benchmarks"]
        pick = lambda d, c, k: next(x[k]["mean"] for x in b if not x.get("is_context_prefill_phase")
                                    and x["context_size"] == d and x["concurrency"] == c)
        rows.append({"seq": s["seq"], "profile": s["profile"], "seconds": round(hi - lo, 1), "gpu_kj": round(kj, 2),
                     "energy_coverage": [round(x, 3) for x in cov], "peak_acpi_c": round(peak, 1),
                     "c1_decode": round(pick(0, 1, "tg_throughput"), 1), "c1_prefill": round(pick(0, 1, "pp_throughput")),
                     "c1_prefill_from_ttft": round(2048 / (pick(0, 1, "e2e_ttft") / 1000)),
                     "c4_decode_total": round(pick(0, 4, "tg_throughput"), 1)})
    summ = {}
    for prof in ("N", "L"):
        rs = [r for r in rows if r["profile"] == prof]
        if not rs: continue
        summ[prof] = {k: round(statistics.mean(r[k] for r in rs), 2) for k in
                      ("c1_decode", "c1_prefill", "c1_prefill_from_ttft", "c4_decode_total", "seconds", "gpu_kj")}
        summ[prof]["peak_acpi_c"] = max(r["peak_acpi_c"] for r in rs); summ[prof]["passes"] = len(rs)
    json.dump({"passes": rows, "summary": summ}, open(out / "results.json", "w"), indent=1)
    print(json.dumps(summ, indent=1))


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--analyze":
        analyze(Path(sys.argv[2]), sys.argv[3].split(","))
    else:
        main()
