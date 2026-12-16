# December 16, 2026: DeepSeek V4.1 Flash 1214 (two Sparks) and Qwen4-35B-A3B QAD (one Spark) for the README tables

These rows were measured to add the two December models to the README's quality table and its
speed/energy/heat table. They follow the November protocol as closely as possible. Every number is our own
measurement. Raw records, with host addresses and GPU UUIDs removed, are in
[experiments/readme-tables-20261216](../experiments/readme-tables-20261216).

## Setups

- **DeepSeek V4.1 Flash 1214, two Sparks.**
  - Weights: Mia-AiLab EXL3 2.9 bpw @8aa45ea4.
  - Engine: Mia's 2-Spark TensorFold recipe
    ([MiaAI-Lab/DeepSeek-V4.1-Flash-1214-2x-DGX-Sparks](https://github.com/MiaAI-Lab/DeepSeek-V4.1-Flash-1214-2x-DGX-Sparks)
    @67f7fe4b).
  - Layout: TP=2 over a direct 200 Gb RoCE link.
  - Serving settings: 1,048,576-token context, 4 request slots, a KV pool of 1.05M tokens, prompt cache on, vision off,
    top_p 0.95, DSpark speculative decoding.
- **Qwen4-35B-A3B QAD + DFlash2 (our setup D), one Spark.**
  - Recipe: [recipes/qwen4-35b-a3b-vllm-qad-dflash2](../recipes/qwen4-35b-a3b-vllm-qad-dflash2/), started as published.
  - Engine: stock `vllm/vllm-openai:qwen4`.
  - Weights: local-inference-lab/Qwen4-35B-A3B-NVFP4 @79ff2f57.
  - Drafter: RadixArk DFlash2 with 5 draft tokens; MXFP8 layers on Marlin.
  - Serving settings: 262,144-token context, up to 16 sequences.
  - It ran on the same Spark as the November rows.

## Protocol

- **Quality:** tool-eval-bench 3.0.1.dev9 hard mode, 104 scenarios, seed 42, thinking off, one run.
  - DeepSeek's run is from the same day at the same serving settings, taken from its full-suite run that morning.
  Both reports: [experiments/readme-tables-20261216/quality](../experiments/readme-tables-20261216/quality/).
  - Qwen4 was rerun on this Spark. Its December 14 run on the second Spark scored 88 (183/208).
- **Throughput matrix** ([paired_matrix.py](../experiments/readme-tables-20261216/paired_matrix.py)):
  - llama-benchy 0.4.1.dev1: pp2048 and exactly 128 generated tokens, at depths 0/4096/8192 and concurrency 1/2/4.
  - Three measured runs plus one warm-up per shape, thinking off.
  - Each model makes four passes, **Normal → 60% → 60% → Normal**, with the server kept loaded throughout.
  - **60% profile:** a GPU clock ceiling of 1,800 MHz plus CPU frequency ceilings at 60% of hardware maximum. It uses
    the same `clock_profile.py` as November, applied on **both** Sparks for DeepSeek and restored after every pass.
  - Before pass 1, each model got an untimed warm-up (5 minutes for DeepSeek, 3 for Qwen4).
- **Energy:** trapezoidal integration of GPU-reported power from `telemetry.py`, sampled once per second, over the
  matrix only.
  - For DeepSeek, energy is the **sum of both GPUs**, and the peak temperature is the hotter of the two machines.
  - GPU-reported energy excludes CPU, NVMe, fans and PSU losses. No wall meter was available.
- **Prompt cache:** each pass used a new numpy seed, so its prompt text was new to the server. This matters for
  DeepSeek, whose prompt cache persists on disk across restarts. A first DeepSeek attempt reused seeds from a smoke
  test: two passes hit the cache and the engine was still warming up. That attempt was discarded. Its records are not
  used here.

## Results (mean of the two passes per profile)

DeepSeek's "c1 prefill" is computed as 2,048 tokens ÷ time to first token. The engine streams its first SSE chunk
before prefill completes, so llama-benchy's own prefill estimate is meaningless for it: it reported 0.75–0.99
million tok/s. Qwen4's prefill is llama-benchy's usual figure, as for the November rows; derived from time to first
token instead, it would be 4,033 (Normal) and 3,548 (60%).

| Model | Profile | c1 decode | c1 prefill | c4 decode total | Matrix s | GPU kJ | Peak ACPI °C |
|---|---|---:|---:|---:|---:|---:|---:|
| DeepSeek 1214, 2 Sparks | Normal | 53.5 | 2,002 | 66.2 | 353.4 | 42.09 | 78.5 |
| DeepSeek 1214, 2 Sparks | 60% | 54.8 | 1,762 | 62.2 | 385.0 | 22.56 | 62.4 |
| Qwen4-35B-A3B QAD | Normal | 64.1 | 3,805 | 129.1 | 235.1 | 10.90 | 70.9 |
| Qwen4-35B-A3B QAD | 60% | 69.8 | 3,308 | 142.3 | 245.1 | 5.29 | 58.7 |

Under the 60% profile, GPU-reported energy fell **46.4%** for DeepSeek, with elapsed time **+8.9%**. For Qwen4,
energy fell **51.5%**, with time **+4.3%**.

### Per pass

| Model | Pass | Profile | c1 decode | c1 prefill | c4 total | s | kJ | Peak °C |
|---|---|---|---:|---:|---:|---:|---:|---:|
| DeepSeek | 1 | Normal | 57.3 | 2,001 | 65.6 | 353.7 | 42.07 | 78.5 |
| DeepSeek | 2 | 60% | 57.0 | 1,723 | 62.3 | 385.0 | 22.55 | 62.3 |
| DeepSeek | 3 | 60% | 52.5 | 1,800 | 62.0 | 385.0 | 22.57 | 62.4 |
| DeepSeek | 4 | Normal | 49.7 | 2,002 | 66.8 | 353.1 | 42.10 | 77.9 |
| Qwen4 | 1 | Normal | 64.6 | 3,752 | 126.0 | 240.1 | 11.02 | 70.9 |
| Qwen4 | 2 | 60% | 61.7 | 3,259 | 153.1 | 250.1 | 5.35 | 58.7 |
| Qwen4 | 3 | 60% | 77.8 | 3,357 | 131.5 | 240.1 | 5.23 | 58.4 |
| Qwen4 | 4 | Normal | 63.6 | 3,858 | 132.1 | 230.1 | 10.79 | 70.5 |

## Caveats

- **Decode speed is noisy on these random-text prompts.** Both models use speculative decoding, and how many drafts
  are accepted varies from prompt to prompt. Single-request decode moved by 5–16 tok/s between passes of the same
  profile, so the 60% profile's slightly *higher* mean decode is noise, not a real speedup. Real-coding decode is much
  higher because more drafts are accepted: about 85 tok/s for DeepSeek and 100.7 for Qwen4 D in our December suites.
  Matrix time, energy and temperature were steady between passes.
- **Cooling differs from November.** These rows ran with
  [spark_chill](https://github.com/darshwizard/spark_chill) fan control (step curve 30/40/54/75/100%). The November rows
  ran on stock firmware fan behavior. Peak temperatures are not directly comparable across the two campaigns.
- **The configurations differ.** DeepSeek uses two Sparks and a 1M context, and its c2/c4 requests share 4 engine
  slots. The November single-Spark rows used 32K context, or 256K for the November DeepSeek SAGE row.
- **The two models' quality runs aren't paired.** DeepSeek's quality run came from its morning full suite, not this
  afternoon's session; the serving settings were identical.
