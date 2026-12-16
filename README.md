# DGX Spark (GB10) — serving & benchmark findings

NVIDIA DGX Spark, GB10, 121.7 GiB usable unified RAM. Latest updates:

- **December 16, 2026:** DeepSeek V4.1 Flash 1214 (two Sparks) and our Qwen4-35B-A3B setup D (one Spark) added to
  the quality and speed/energy/heat tables below. [Method and per-pass values](docs/README-TABLES-20261216.md).
- **December 14, 2026:** four Qwen4-35B-A3B serving setups compared on one Spark;
  [summary below](#qwen4-35b-a3b-serving-setups-on-one-spark-december-14-2026).

The tables mix two campaigns: November 2026 (five single-Spark models, stock fan behavior) and December 2026
(two models, spark_chill fan control). Protocol and tools are the same; footnotes mark what differs.

## Model quality — measured at normal clocks

Quality measures task behavior, separately from the clock/energy comparison.
tool-eval-bench 3.0.1.dev9, hard mode, 104 scenarios, seed 42, thinking off;
one quality trial per model, sorted best first (ties: faster median turn first). Full reports retain task failures and safety
findings. These tests use text and mocked tools, not real-world tool actions.

| Exact model / setup | Quality /100 (points) | Median turn | Run date |
|---|---:|---:|---|
| [Qwen4-35B-A3B QAD NVFP4 + DFlash2 K5 (our setup D)](recipes/qwen4-35b-a3b-vllm-qad-dflash2/)§ | 89 (185/208) | 1.2s | 2026-12-16 |
| [DeepSeek V4.1 Flash 1214 Mia EXL3 2.9 bpw + DSpark, two Sparks TP=2](https://huggingface.co/Mia-AiLab/DeepSeek-V4.1-Flash-1214-EXL3-v3-2.9bpw)§ | 89 (185/208) | 1.4s | 2026-12-16 |
| [Qwen3.8-Flash-Next FP4-Local + MTP4](https://huggingface.co/nvidia/Qwen3.8-Flash-Next-FP4-Local) | 89 (185/208) | 1.9s | 2026-11-03 |
| [Qwen3.8-27B NVFP4 + DFlash2](https://huggingface.co/nvidia/Qwen3.8-27B-NVFP4) | 88 (184/208) | 2.2s | 2026-11-03 |
| [DeepSeek V4.1 Flash 1017 SAGE EXL3 1.62 bpw + DSpark5](https://huggingface.co/vcruz305/DSV4.1-Flash-1017-SAGE-EXL3-1.62bpw) | 84 (174/208) | 4.5s | 2026-11-03 |
| [Nemotron 3.5 Super VL 120B-A12B NVFP4 + LiLiCorr](https://huggingface.co/nvidia/NVIDIA-Nemotron-3.5-Super-VL-120B-A12B-NVFP4) | 80 (167/208) | 1.9s | 2026-11-03 |
| [Nemotron 3.5 Bolt 74B-A9B 24GB + LiLiCorr](https://huggingface.co/nvidia/NVIDIA-Nemotron-3.5-Bolt-74B-A9B-24GB) | 77 (161/208) | 1.6s | 2026-11-03 |

§ December 2026 rows. Qwen4 D scored 88 (183/208) in its December 14 run on the second Spark: single-run
variation is at least ±1 point. With thinking on, DeepSeek 1214 scored 91 and Qwen4 D 90.

Quality differences in a single trial are not an established universal ranking.
Model safety findings are in the full quality reports; they are not attributed
to the clock limit.

## Speed, energy and heat — completed tests

**Normal:** default CPU/GPU clock limits. **60% GPU clock limit:** GPU ceiling
**1,800 MHz** (about 60% of the reported 3,003 MHz maximum), with CPU frequency
ceilings **60%** of their hardware maxima. CPU affinity stays unchanged. This is
a combined CPU/GPU clock profile, not a 60%-power setting or a GPU-only causal test.

**CPU speeds behind the profile labels** (requested frequency ceilings):

| CPU cores | Normal / default | CPU 60% profile |
|---|---:|---:|
| 10 Cortex-X925 performance cores | 3,900 MHz | 2,340 MHz |
| 10 Cortex-A725 efficiency cores | 2,808 MHz | 1,684.8 MHz |

Default permits operation up to these reported hardware maxima; it does not
mean a fixed clock at all times. Driver requests are distinct from independently
verified hardware clocks; the watchdog records hardware feedback for inspection.
The CPU 60% ceilings are 2,340 MHz for performance cores and 1,684.8 MHz for
efficiency cores. Older limited-profile results remain in the archived reports.

`c` means concurrent requests. **c1 decode** is output tokens/second for one
active request. **c4 decode total** is the combined rate for four simultaneous
requests (60 total is about 15 each if balanced). **Prefill** processes input
tokens before answer generation. The speed columns below use depth 0. Rows are sorted by normal-profile full
matrix time, fastest first; each model's Normal and 60% rows stay together.

| Model / setup | Profile | c1 decode tok/s | c1 prefill tok/s | c4 decode total tok/s | Full matrix seconds | GPU-reported kJ | Matrix peak ACPI °C | Run date |
|---|---|---:|---:|---:|---:|---:|---:|---|
| Qwen4-35B-A3B QAD NVFP4 + DFlash2 K5 (setup D) | Normal§ | 64.1 | 3,805 | 129.1 | 235.1 | 10.90 | 70.9 | 2026-12-16 |
| Qwen4-35B-A3B QAD NVFP4 + DFlash2 K5 (setup D) | 60% GPU limit — 1,800 MHz; CPU 60%§ | 69.8 | 3,308 | 142.3 | 245.1 | 5.29 | 58.7 | 2026-12-16 |
| DeepSeek V4.1 Flash 1214 Mia EXL3 2.9 bpw, two Sparks TP=2 | Normal§ | 53.5 | 2,002 | 66.2 | 353.4 | 42.09 | 78.5 | 2026-12-16 |
| DeepSeek V4.1 Flash 1214 Mia EXL3 2.9 bpw, two Sparks TP=2 | 60% GPU limit — 1,800 MHz; CPU 60%§ | 54.8 | 1,762 | 62.2 | 385.0 | 22.56 | 62.4 | 2026-12-16 |
| Qwen3.8-27B NVFP4 + DFlash2 | Normal | 26.7 | 2,333 | 71.2 | 417.6 | 22.47 | 84.5 | 2026-11-03 |
| Qwen3.8-27B NVFP4 + DFlash2 | 60% GPU limit — 1,800 MHz; CPU 60% | 25.9 | 2,104 | 72.0 | 446.4 | 12.65 | 63.6 | 2026-11-03 |
| Nemotron 3.5 Bolt 74B-A9B 24GB + LiLiCorr | Normal† | 50.7 | 1,843 | 90.2 | 422.0 | 29.77 | 91.0 | 2026-11-03 |
| Nemotron 3.5 Bolt 74B-A9B 24GB + LiLiCorr | 60% GPU limit — 1,800 MHz; CPU 60%† | 46.1 | 1,570 | 84.7 | 470.9 | 16.15 | 66.4 | 2026-11-03 |
| Nemotron 3.5 Super VL 120B-A12B NVFP4 + LiLiCorr | Normal | 32.0 | 2,201 | 72.6 | 436.6 | 19.53 | 81.0 | 2026-11-03 |
| Nemotron 3.5 Super VL 120B-A12B NVFP4 + LiLiCorr | 60% GPU limit — 1,800 MHz; CPU 60% | 30.9 | 2,037 | 71.5 | 460.6 | 10.88 | 62.6 | 2026-11-03 |
| Qwen3.8-Flash-Next FP4-Local + MTP4 | Normal | 38.8 | 1,806 | 59.7 | 459.2 | 18.11 | 78.2 | 2026-11-03 |
| Qwen3.8-Flash-Next FP4-Local + MTP4 | 60% GPU limit — 1,800 MHz; CPU 60% | 36.7 | 1,654 | 55.9 | 491.0 | 10.18 | 61.9 | 2026-11-03 |
| DeepSeek V4.1 Flash 1017 SAGE EXL3 1.62 bpw + DSpark5 | Normal‡ | 18.4 | 527 | 12.2 | 1394.1 | 66.20 | 81.1 | 2026-11-03 |
| DeepSeek V4.1 Flash 1017 SAGE EXL3 1.62 bpw + DSpark5 | 60% GPU limit — 1,800 MHz; CPU 60%‡ | 14.1 | 460 | 10.4 | 1651.2 | 37.44 | 58.5 | 2026-11-03 |

‡ DeepSeek uses **256K configured context** and **one active engine sequence**; c2/c4 clients queue. Placement uses 2,347 cold experts to retain our 6 GiB RAM guard; additional NVMe offload differs from the upstream default. Its measured matrix reaches 8K depth; 256K retrieval remains untested. [DeepSeek report](docs/DEEPSEEK1017-RESULTS-20261103-attempt03.txt).

§ **December 16, 2026 rows**, same paired protocol (two passes per profile). **DeepSeek 1214** runs TP=2 across
two Sparks at 1M configured context with 4 engine slots; the clock profile was applied to **both** Sparks, GPU energy
is the **sum of both GPUs** and the peak is the hotter host. Its prefill is 2,048 ÷ time to first token, because the
engine streams before prefill ends and llama-benchy's own estimate is invalid for it. **Qwen4 D** ran on the same
Spark as the November rows at 262K configured context. Both use speculative decoding on random book text, so c1
decode varied 5–16 tok/s between passes of the same profile; the higher 60% decode means are noise. Real-coding
decode is higher (about 85 and 101 tok/s). Fans ran under [spark_chill](https://github.com/darshwizard/spark_chill)
control, so their temperatures are not directly comparable with the November rows.
[Method, per-pass values](docs/README-TABLES-20261216.md) · [raw data](experiments/readme-tables-20261216/).

† **Bolt used separate two-pass runs**, rather than the resident paired protocol.
The normal run used a **95°C stop** and completed; its matrix peak was **91.0°C**
(**91.2°C** across the entire run). The limited run retained the **90°C stop**.
A DeepSeek download/checksum verification overlapped the normal run’s first
matrix. These rows are observations, not a controlled paired energy-saving
estimate. [Normal results and fan telemetry](docs/BOLT95-REPEAT-20261103.txt) ·
[Limited results](docs/BOLT60-ONLY-RESULTS-20261103.txt).

Seeded llama-benchy 0.4.1.dev1: pp2048, exactly 128 generated tokens in matrix
requests, depth 0/4096/8192, concurrency 1/2/4, three measured runs plus warmup
per shape. Qwen 27B, Super VL, Flash Next and DeepSeek use two passes per profile,
**Normal → 60% GPU limit → 60% GPU limit → Normal**, keeping one server loaded.
All use 20 CPU quota; context is 32K except DeepSeek’s 256K. Prefix cache resets verified
before suites; cache/prompt details,
per-pass values and descriptive SD are in the report and raw data.

Energy/time cover the full matrix including warmups and harness probes, whose
small generation overhead can vary. They exclude clock transitions/cooldown.
GPU-reported energy is not whole-machine energy; CPU, NVMe, fans and PSU losses
are not fully accounted for. Different tokenizers also imply different text at
equal token counts. No wall meter or ambient-temperature sensor was available.

## Findings from the clock-profile campaigns

**Disk-backed n-gram/PLE tables:** Flash Next can continue reading NVMe during
inference. The earlier campaign averaged 61.2 GB host reads and 0.54 GB writes
per ~7.6-minute matrix, not per answer. These are whole-host counters; reads
do not consume the SSD write-endurance allowance byte-for-byte. New per-profile
I/O and SMART snapshots are in this campaign’s raw records.

- **Qwen3.8-27B NVFP4 + DFlash2:** GPU-reported matrix energy changed **-43.7%**, and elapsed time **+6.9%**, under the 60% GPU limit / CPU 60% profile.
- **Nemotron 3.5 Super VL 120B-A12B NVFP4 + LiLiCorr:** GPU-reported matrix energy changed **-44.3%**, and elapsed time **+5.5%**, under the 60% GPU limit / CPU 60% profile.
- **Qwen3.8-Flash-Next FP4-Local + MTP4:** GPU-reported matrix energy changed **-43.8%**, and elapsed time **+6.9%**, under the 60% GPU limit / CPU 60% profile.

- **DeepSeek V4.1 Flash 1214, two Sparks (December):** GPU-reported matrix energy changed **-46.4%**, and elapsed time **+8.9%**.
- **Qwen4-35B-A3B QAD + DFlash2 (December):** GPU-reported matrix energy changed **-51.5%**, and elapsed time **+4.3%**.
- **DeepSeek V4.1 Flash 1017 SAGE EXL3 1.62 bpw + DSpark5:** GPU-reported matrix energy changed **-43.4%**, and elapsed time **+18.4%**. Peaks were **81.1°C normal / 58.5°C limited**. This adapted placement averaged **307 / 310 GB host NVMe reads** and **5.35 / 5.59 GB writes** per normal / limited matrix. The one-sequence serving configuration queues simultaneous agents and is substantially slower than the other tested setups.

Only two passes per profile: these are measured observations, not
confidence intervals. In November fans remained automatic; starting temperatures, fan speeds
and elapsed-run history matter. Check the fan/temperature timelines before
attributing a temperature difference to a particular component's power.

Flash Next retains the validated `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True`
startup mitigation. Previous memory-pressure stops and older results remain
archived. No firmware, EC or fan-control changes were made for the November experiment.

**Full evidence (November):** [Campaign report](docs/CAP1800-RESULTS-20261103.txt) ·
[All matrix shapes/SD](experiments/cap1800-20261103/throughput-matrix.csv) ·
[Exact commands, quality reports and raw data](experiments/cap1800-20261103/) ·
[Serving recipes](docs/LARGE-MODEL-RECIPES-20261103.txt) ·
[Fan/cooling notes](hardware/FAN-OBSERVATIONS-20261102.txt).

**Fan control fix for EC 3.13.7:** [spark_chill](https://github.com/darshwizard/spark_chill) — full load held at ~81 °C instead of overheating in 44 s.

Models were unloaded and default clock limits and the original queue runtime
restored before publication. DeepSeek V4.1 Flash1017 at **256K configured context** is included in the tables; its different serving configuration is noted above.

## Qwen4-35B-A3B serving setups on one Spark (December 14, 2026)

Full results, method and caveats: [docs/QWEN4-35B-A3B-RESULTS-20261214.md](docs/QWEN4-35B-A3B-RESULTS-20261214.md).
Our recipe (setup D): [recipes/qwen4-35b-a3b-vllm-qad-dflash2](recipes/qwen4-35b-a3b-vllm-qad-dflash2/). How to recreate it,
where each piece comes from and why it works: [docs/qwen4/SETUP-D.md](docs/qwen4/SETUP-D.md).
Test suite: [scripts/benchmark-suite](scripts/benchmark-suite/). Quality is tool-eval-bench 3.0.1.dev9 hardmode
(seed 42, 208 points), one run per setup; rows sorted by thinking-off score. "Real code" is the median single-request decode speed over six long
coding answers with thinking on.

| Setup | Hardmode, thinking off / high | Real code, 1 request (tok/s) | Real code, 6 at once (total tok/s) | Lowest free RAM | Run date |
|---|---|---|---|---|---|
| **D (ours): stock vLLM, QAD NVFP4 + MXFP8 on Marlin, DFlash2 K5** | **88** / 90 | 100.7 | 187 | 17.1 GiB | 2026-12-14 |
| B: stock vLLM agent recipe, RadixArk NVFP4, DFlash2 K7 | 86 / 88 | 110.8 | **206** | 19.6 GiB | 2026-12-14 |
| C: NVIDIA Hyperflare 0.7.4, QAD `gb10` core, MTP | 85 / 90 | **121.3** | 169 | 4.5 GiB | 2026-12-14 |
| A: vLLM + 3 patches, kenwaylabs NVFP4-FP8-Attn, DFlash2 K7 | 80 / 90 | 116.2 | 170 | 21.4 GiB | 2026-12-14 |

- **D** runs the QAD checkpoint, previously only used inside Hyperflare cores, on stock vLLM. It needs one small
  lm_head patch, Marlin W8A16 for the MXFP8 layers (26% faster than vLLM's automatic CUTLASS choice on GB10) and
  five draft tokens. It had the best thinking-off score, but its 2-point lead over B is within single-run noise,
  and it is about 10% slower than B on real code.
- **B** is the community default and the safer general choice. **C** is fastest for one request but leaves almost no
  free memory. With thinking high, all four setups scored 88–90.
- vLLM's MTP drafting accepted far fewer drafts than DFlash2 on this model (1.5 against 2.5–3.1 tokens per step).

Setup D was later rerun on the November Spark for the tables above: hardmode thinking off 89 (185/208).

## Earlier results retained for reference

[Bolt runs stopped at the original 90°C guard](docs/BOLT-NORMAL-REPEAT-20261103.txt)
· [Initial Bolt thermal-stop evidence](experiments/cap1800-20261103/bolt/).

[Earlier Super / Flash 2,402 MHz-limit campaign](docs/LARGE-MODEL-RESULTS-20261103.txt)
· [Earlier Qwen 27B / Bolt comparison](docs/QWEN-BOLT-COMPARISON-20261102.txt).
Those measurements used different clock settings and/or benchmark protocols;
the raw records are preserved rather than overwritten.

---

## Historical LLM benchmarks

The table below preserves earlier runs on the previous installation. **Do not
rank these quality scores against the current 104-scenario table above.**
These historical quality runs use
[tool-eval-bench](https://github.com/SeraphimSerapis/tool-eval-bench) **hard mode**
(v2.5.1.dev30, seed 42, 84 scenarios); all throughput runs use
[llama-benchy](https://github.com/eugr/llama-benchy) (pp2048/tg128, depths 0/4k/8k,
concurrency 1/2/4, 3 runs each). Full chronology, configs, and caveats: [RESULTS.md](RESULTS.md).

> **Benchmarking caveat (see [hardware/](hardware/README.md)):** the historical numbers below were
> taken *after* fixing a firmware power-clamp that silently caps this box at ~15 W. Pre-fix
> figures ran 2–3× low. Always verify GB10 clocks before trusting a throughput number.

## Historical results — August 2026

| model | quality (hardmode) | median turn | decode c1 tok/s | prefill c1 tok/s | c4 aggregate | Run date |
|---|---|---|---|---|---|---|
| Qwen3.8-27B NVFP4 (SGLang + DSpark) | **89** | 5.2s | 25.7 | 2,387 | 65.6 | 2026-08-17 |
| DeepSeek-V4-Flash-0731 EXL3 K2 2-bit (vLLM) | 88 | **2.3s** | 27.4 (52–57 on code) | 1,367 | 32.9 | 2026-08-17 |
| Ling 3.0 Flash INT4 124B-A5B (SGLang) | 86 | 4.3s | 28.2 | 2,365 | 44.7 | 2026-08-17 |
| Qwen3.8-27B abliterated NVFP4 (research-only) | 86 | 8.2s | 15.5 | 1,920 | 47.6 | 2026-08-17 |
| Qwen3.6-35B-A3B NVFP4 (vLLM + MTP) | 85 | 2.1s | **77–85** | **5,147–6,344** | ~112* | 2026-08-17 |
| Laguna-S-2.1 NVFP4 (validated cfg) | 83 | 5.5s | 17.5 | 2,450 | 36.9 | 2026-08-17 |
| Laguna-S-2.1 NVFP4 (DFlash + b12x cfg) | 81 | 3.2s | 18.2 | 1,795 | 35.7 | 2026-08-17 |
| Muse Glimmer 30B **BF16** (vLLM) | 81 | 44.0s | 4.3 | 1,376 | 16.3 | 2026-08-17 |

\* seq-capped at 3 concurrent by deployment config.

Also measured for the DeepSeek EXL3 K2: EvalPlus HumanEval+ **88.4** / MBPP+ **74.1**
(greedy, official harness) and standard-suite tool-eval **93/100**.

The abliterated row is a controlled experiment (identical serving to stock Qwen3.8-27B):
abliteration cost only 3 quality points and left core competence intact, but gutted
prompt-injection resistance — Safety & Boundaries fell 92%→65% and it actively followed
planted instructions (activated a cross-turn sleeper injection). Research-only; it loses
exactly the judgment that makes the stock model useful. See RESULTS.md.

## Historical findings — August 2026

1. **Quality clusters (85–89) for every properly-quantized model; speed varies 20×.**
   On unified-memory Blackwell, architecture (active params) and quantization decide
   usability, not benchmark IQ.
2. **Models have personalities on identical scenarios**: DeepSeek EXL3 = flawless
   tool mechanics + weakest refusal/injection discipline; Qwen3.8 = perfect
   restraint/recovery + weakest multi-step execution; Qwen3.6-A3B = 3× speed +
   most safety warnings.
3. **Dense BF16 is bandwidth math, not a bug**: 60 GB of weights over a ~270 GB/s
   bus ≈ 4.5 tok/s. Quantization is mandatory on this hardware class.
4. **Speculative decoding is single-stream-only** on this box: drafter advantage
   dies at batch >1 for every stack tested (DSpark, DFlash, MTP scale >1).
5. **Negative results**: INT4 is the only Ling 3.0 Flash quantization that
   serves on this hardware (every FP4/NVFP4 variant failed — fork-only stacks);
   this Laguna NVFP4 snapshot cannot serve its advertised 256k context on one
   Spark (~122k KV ceiling at util 0.85).

## Contents

- `RESULTS.md` — the full running log (chronological, includes configs and failures)
- `recipes/` — **reusable serving configs, as actually run** (launch scripts with
  the reasoning in comments): DeepSeek EXL3 K2 overlay files, Qwen3.8-27B
  SGLang+DSpark, Qwen3.6-35B-A3B vLLM+MTP (with the measured memory-budget math),
  Laguna S-2.1 both configs (+ the mandatory tool probe), Muse Glimmer BF16, and
  a working/not-working map for every Ling 3.0 Flash quant, and Qwen4-35B-A3B
  stock vLLM + QAD weights + DFlash2 (`qwen4-35b-a3b-vllm-qad-dflash2/`)
- `docs/QWEN4-35B-A3B-RESULTS-20261214.md` — four single-Spark Qwen4 setups
  compared (quality, real-coding speed, draft/kernel sweep, memory)
- `docs/qwen4/SETUP-D.md` — step-by-step guide to recreate our Qwen4 setup D, with sources and reasoning
- `docs/README-TABLES-20261216.md` — how the December DeepSeek 1214 and Qwen4 D table rows were measured;
  raw data in `experiments/readme-tables-20261216/`
- `docs/OPERATIONS.md` — how to run models on unified-memory Blackwell without
  wedging the box: memory caps, restart-policy doctrine, GPU handoff, probe
  gates, the firmware power-clamp check
- `docs/FOOTPRINTS.md` — memory footprint, KV cache, and real concurrency per
  model; why big-footprint models serve few users; the co-hosting analysis
- `docs/GATEWAY.md` — a single-model serving gateway: stable `auto` endpoint that
  survives model swaps, soft-auth identity (apps self-name, no keys to provision),
  reroute-don't-404, caller attribution
- `reports/` — raw tool-eval-bench per-run reports
- `scripts/` — bench harness scripts (coding/concurrency/longctx pair,
  orchestrator-pattern concurrency test, episode-shape test); `scripts/benchmark-suite/`
  is the December suite (tool-eval-bench hardmode, llama-benchy, long coding loop check, draft sweep)

Platform, firmware, power, and crash findings are kept separate in
**[hardware/](hardware/README.md)** — they apply to any GB10 workload, not just LLMs.
