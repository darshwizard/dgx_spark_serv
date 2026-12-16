# Recreate our Qwen4-35B-A3B "setup D" on one DGX Spark

Setup D serves Qwen4-35B-A3B on a single DGX Spark (GB10) with:
- a pinned, unmodified **stock vLLM image** (`vllm/vllm-openai:qwen4`);
- the **QAD NVFP4 checkpoint** from local-inference-lab;
- the **RadixArk DFlash2 drafter** with **5 draft tokens**;
- the checkpoint's MXFP8 layers forced onto **Marlin** kernels.

Everything needed is in [recipes/qwen4-35b-a3b-vllm-qad-dflash2](../../recipes/qwen4-35b-a3b-vllm-qad-dflash2/): `serve.sh`
and one small patch. This page explains each piece, where it came from and why it is there, then walks through a
from-scratch install with checks along the way.

Measured results (all our own, one Spark):

| Test | Result | Run date |
|---|---|---|
| tool-eval-bench 3.0.1.dev9 hard mode, thinking off | 89 (185/208); 88 (183/208) in an earlier run on a second Spark | 2026-12-16, 2026-12-14 |
| tool-eval-bench hard mode, thinking high | 90 | 2026-12-14 |
| Real coding, thinking on, 1 request (median decode) | 100.7 tok/s | 2026-12-14 |
| Real coding, 6 requests at once (total) | 187 tok/s | 2026-12-14 |
| Coding sweep, thinking off, 1 request / 8 at once | 114.3 / 328 tok/s | 2026-12-14 |
| llama-benchy pp2048/tg128, 1 request, depth 0 (random text) | 64.1 tok/s decode, 3,805 tok/s prefill | 2026-12-16 |
| Lowest free system memory during the full suite | 17.1 GiB | 2026-12-14 |

Comparison with three other community setups:
[docs/QWEN4-35B-A3B-RESULTS-20261214.md](../QWEN4-35B-A3B-RESULTS-20261214.md). Clock-profile and energy rows: the
main [README](../../README.md#speed-energy-and-heat--completed-tests).

## What is different, where it came from, and why it works

Setup D is the community "stock vLLM agent" recipe with its weights swapped for the QAD checkpoint, plus the three
changes that swap requires.

| Piece | Source | What setup D does with it | Why |
|---|---|---|---|
| Engine image | `vllm/vllm-openai:qwen4`, pinned by digest `sha256:63a160da…` | Used unmodified; patches run at container start | Stock images are reproducible and easy to update. Nothing is rebuilt. |
| Base serving flags | arturo.lopez20's "stock vLLM agent" recipe, [NVIDIA forum topic 391684](https://forums.developer.nvidia.com/t/391684), 2026-12-09 (our setup B) | Kept as is: Rust frontend, FP8 KV cache, BF16 indexer KV, Engram disk offload, Marlin MoE, prefix caching, chunked prefill, full CUDA graphs | B was already the community default and loops less on long answers. |
| Anti-loop sampling | Same recipe | temperature 1.0, top_p 0.95, top_k 20, presence_penalty 1.5, min_p 0.05 as server defaults | Qwen4 tends to overthink and repeat itself on long runs. Setup D produced no loops and no cap hits on our six long coding answers. |
| DFlash2 taps patch | `apply_dflash2_taps.py` from [prestonlogan/Qwen4-35B-Single-DGX-Spark](https://github.com/prestonlogan/Qwen4-35B-Single-DGX-Spark) @5509c884 | Downloaded at a pinned commit and sha256-checked by `serve.sh` | The DFlash2 drafter reads hidden states from the target model, and the stock image doesn't expose them. |
| Thinking-budget patch | `apply_thinking_budget.py` from [jtoberling/qwen4recipes](https://github.com/jtoberling/qwen4recipes) @b32baf8d | Same: pinned and checked; default budget 65,536 tokens | Caps runaway reasoning when the client sends no budget. |
| **Weights** | [local-inference-lab/Qwen4-35B-A3B-NVFP4](https://huggingface.co/local-inference-lab/Qwen4-35B-A3B-NVFP4) @79ff2f57: routed experts NVFP4, trained with quantization-aware distillation (QAD); attention, shared experts and lm_head MXFP8 | **Replaces** RadixArk NVFP4; the recipe's online `--quantization-config` override is dropped | QAD trains the 4-bit experts to match the full model instead of rounding after training. Before our test these weights had only run inside NVIDIA Hyperflare "cores". They are already quantized, so no online override is needed. |
| **lm_head patch** | Ours: [`apply_lmhead_quant.py`](../../recipes/qwen4-35b-a3b-vllm-qad-dflash2/apply_lmhead_quant.py), following the checkpoint README's runtime notes | Adds `quant_config=self.quant_config` to the `ParallelLMHead` call in vLLM's Qwen4 model and MTP files | Stock vLLM builds lm_head unquantized, so the packed MXFP8 lm_head can't load. The patch checks the file hashes, refuses unknown versions and is safe to run twice. |
| **Marlin for MXFP8** | Our draft/kernel sweep | `--kernel-config '{"linear_backend_per_quant":{"mxfp8":"marlin"}}'` | On GB10, vLLM's automatic choice for MXFP8 (FlashInfer CUTLASS W8A8) ran at 79.6 tok/s for one request, against **107.0** with Marlin W8A16. Marlin also keeps 16-bit activations; low-precision decode activations raise KL divergence in other engines' reports. |
| Drafter | [RadixArk/Qwen4-35B-A3B-Dflash2](https://huggingface.co/RadixArk/Qwen4-35B-A3B-Dflash2) @cb9d9b21 | Shares the target's MXFP8 lm_head, so the recipe's `draft_lm_head_quantization` is dropped; its own MLPs stay NVFP4 weight-only | DFlash2 accepted 2.5–3.1 tokens per step, against 1.54 for vLLM's built-in MTP drafting on this model. |
| **5 draft tokens, not 7** | Our sweep | `num_speculative_tokens: 5` | With these weights K=5 measured 114.3 / 328 tok/s (1 / 8 requests), against 107.0 / 324 for K=7. The MXFP8 layers make each verify step dearer, so fewer rejected drafts pays off. |

The tradeoff: setup D's 8-bit attention and shared experts make it about 10% slower than setup B on real coding
(100.7 against 110.8 tok/s), where B runs those layers 4-bit weight-only. What you get is the distilled expert
weights. D's thinking-off quality (88–89 against B's 86) is ahead, but by no more than single-run noise.

## Recreate it

### 1. Check prerequisites

- **Hardware:** a DGX Spark or another GB10 machine with 128 GB unified memory. The server caps itself at 75% of GPU
  memory, about 91 GiB. Stop other GPU work first.
- **Software:**
  - Docker with the NVIDIA container runtime: `docker run --rm --gpus all ubuntu nvidia-smi` should print the GPU;
  - the Hugging Face CLI (`pip install -U huggingface_hub`, which provides `hf`);
  - `curl` and `sha256sum`.
- **Disk:** about 45 GB, made up of the image (11 GB), the checkpoint (33 GB) and the drafter (0.75 GB).
- **Network:** needed for the downloads and the first `serve.sh start`, which fetches the two upstream patches. The
  container itself runs with `HF_HUB_OFFLINE=1`.

### 2. Get the recipe and the files

```bash
git clone https://github.com/darshwizard/dgx_spark_serv.git
cd dgx_spark_serv/recipes/qwen4-35b-a3b-vllm-qad-dflash2

docker pull vllm/vllm-openai@sha256:63a160daa7b2c7eac713d2097c6d84d52d4ccf9a935788acdd610a563d39d286

hf download local-inference-lab/Qwen4-35B-A3B-NVFP4 --revision 79ff2f57e1debb9133b79db88fccacb63019268c
hf download RadixArk/Qwen4-35B-A3B-Dflash2       --revision cb9d9b21871526620506c9a6fb4d3f5ffff1bdc7
```

Pin the revisions. The QAD repo is marked work-in-progress, so a newer upload may not match the patch hashes or our
results. `serve.sh` expects the files under `~/.cache/huggingface`. If yours are elsewhere, set `HF_HOME_DIR`.

### 3. Start the server

```bash
./serve.sh render        # optional: print the exact container command without starting anything
./serve.sh start         # API on :8000; change it with PORT=8001
./serve.sh logs 200      # follow startup
```

Optional environment variables: `PORT` (8000), `NAME` (container name, `qwen4`), `HF_HOME_DIR`, `MODS_DIR` (where the
downloaded patches are kept, `./mods`).

A cold start takes about 3–4 minutes on a Spark: 25 s to load the weights, then about 2 minutes of compiling and
warming up. When it's done, `curl -s localhost:8000/v1/models` lists `Qwen4-35B-A3B-QAD`.

### 4. Check the startup log

`./serve.sh logs 400` should contain these lines:

```
model.py: patched lm_head quant_config
mtp.py: patched lm_head quant_config
... Using fp8 data type to store kv cache ...
... Model loading took ~21.9 GiB memory ...
... Available KV cache memory: ~60 GiB ...
```

The container exits if a patch prints `unexpected md5 … refusing to patch` or `checksum mismatch`. That means the
image or an upstream patch isn't the pinned version; check the image digest and the revisions.

A warning that `gpu_memory_utilization=0.75 caps this instance` is expected. We keep that cap on purpose, so GB10's
shared system memory keeps about 17 GiB of headroom.

### 5. Run the smoke tests

```bash
# plain answer, thinking off (about 400 tokens in about 3 s on our Spark)
curl -s localhost:8000/v1/chat/completions -H 'Content-Type: application/json' -d '{
  "model":"Qwen4-35B-A3B-QAD",
  "messages":[{"role":"user","content":"Write a Python function that returns the nth Fibonacci number iteratively."}],
  "max_tokens":400, "chat_template_kwargs":{"enable_thinking":false}}'

# tool call: expect finish_reason "tool_calls" and get_weather({"city": "Paris"})
curl -s localhost:8000/v1/chat/completions -H 'Content-Type: application/json' -d '{
  "model":"Qwen4-35B-A3B-QAD",
  "messages":[{"role":"user","content":"What is the weather in Paris?"}],
  "tools":[{"type":"function","function":{"name":"get_weather",
    "parameters":{"type":"object","properties":{"city":{"type":"string"}},"required":["city"]}}}],
  "max_tokens":300, "chat_template_kwargs":{"enable_thinking":false}}'

# drafter is working: accepted / drafts should be about 2.5 on coding prompts (lower on random text)
curl -s localhost:8000/metrics | grep -E '^vllm:spec_decode_num_(accepted_tokens|drafts)_total'
```

Reasoning is **on** by default, at effort `xhigh`. Send `"chat_template_kwargs":{"enable_thinking":false}` for simple
turns, or `"reasoning_effort":"low|medium|high|xhigh"` inside `chat_template_kwargs`. Reasoning comes back in
`reasoning_content` and the answer in `content`. `max_tokens` counts both, so give coding work at least 32,768.

### 6. Measure it yourself (optional)

Our suite is in [scripts/benchmark-suite](../../scripts/benchmark-suite/). `BENCH_TOOLS` must point to a folder that
holds `venv/` (tool-eval-bench 3.0.1.dev9 and llama-benchy 0.4.1.dev1 installed) and checkouts of both tools in
`tool-eval-bench/` and `llama-benchy/`:

```bash
BENCH_TOOLS=/path/to/bench-tools ../../scripts/benchmark-suite/run-suite.sh \
  runs/setup-d http://127.0.0.1:8000 Qwen4-35B-A3B-QAD \
  ~/.cache/huggingface/hub/models--local-inference-lab--Qwen4-35B-A3B-NVFP4/snapshots/79ff2f57e1debb9133b79db88fccacb63019268c local
```

It runs a thinking-toggle probe, then hard-mode quality (thinking off and high), llama-benchy, the forum-style
points and the long-coding loop check. Expect about 88–89 hard mode with thinking off. Speeds depend on prompt
content, because draft acceptance does.

### 7. Stop it, or switch variants

```bash
./serve.sh stop
WEIGHTS=radixark ./serve.sh start          # the original recipe (our setup B): RadixArk NVFP4, K=7
SPEC=mtp ./serve.sh start                  # built-in MTP drafting instead of DFlash2 (slower; for comparison)
K=7 ./serve.sh start                       # setup D with seven draft tokens
MXFP8_BACKEND= ./serve.sh start            # let vLLM pick the MXFP8 kernel (CUTLASS W8A8; about 26% slower here)
```

## Known limits

- **Unevaluated weights.** The QAD checkpoint is published as work-in-progress, with no official quality evaluation.
  Our quality evidence is single runs of tool-eval-bench hard mode.
- **Speed tradeoff.** For pure speed on real coding, setup B is about 10% faster and is what most of the community
  runs.
- **Untested context length.** We serve 262,144 tokens of context with up to 16 sequences. Our tests reached 100K
  tokens of context, not the full 262K.
- **Untested alternative weights.** NVIDIA published an official
  [nvidia/Qwen4-35B-A3B-NVFP4](https://huggingface.co/nvidia/Qwen4-35B-A3B-NVFP4) on 2026-12-14, which we haven't
  tried in this recipe yet.
- **Pinned patches.** The lm_head patch only accepts the exact vLLM files in the pinned image. A newer image needs
  its hashes checked first, and may include an upstream fix that makes the patch unnecessary.
