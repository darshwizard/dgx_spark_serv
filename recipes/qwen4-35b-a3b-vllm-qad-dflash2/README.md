# Qwen4-35B-A3B on one DGX Spark: stock vLLM + QAD NVFP4 weights + DFlash2 (K=5, Marlin MXFP8)

This is our "setup D" from the December 14, 2026 Qwen4 round. It runs on a single Spark and uses a pinned, unmodified
`vllm/vllm-openai:qwen4` image, three small startup patches, and the WIP QAD checkpoint
[`local-inference-lab/Qwen4-35B-A3B-NVFP4`](https://huggingface.co/local-inference-lab/Qwen4-35B-A3B-NVFP4)
with the [`RadixArk/Qwen4-35B-A3B-Dflash2`](https://huggingface.co/RadixArk/Qwen4-35B-A3B-Dflash2) drafter.
Results for this setup and the other setups we compared are in
[docs/QWEN4-35B-A3B-RESULTS-20261214.md](../../docs/QWEN4-35B-A3B-RESULTS-20261214.md).
Step-by-step guide with checks, sources and reasoning: [docs/qwen4/SETUP-D.md](../../docs/qwen4/SETUP-D.md).

```bash
hf download local-inference-lab/Qwen4-35B-A3B-NVFP4 --revision 79ff2f57e1debb9133b79db88fccacb63019268c
hf download RadixArk/Qwen4-35B-A3B-Dflash2 --revision cb9d9b21871526620506c9a6fb4d3f5ffff1bdc7
./serve.sh start          # OpenAI-compatible API on :8000, model "Qwen4-35B-A3B-QAD"
./serve.sh logs           # first start compiles CUDA graphs for several minutes
WEIGHTS=radixark ./serve.sh start   # the original recipe with RadixArk NVFP4 weights and K=7 (our "setup B")
```

## Where it comes from

The base is arturo.lopez20's "stock vLLM agent" recipe
([NVIDIA forum topic 391684](https://forums.developer.nvidia.com/t/391684), December 9, 2026). It includes:

- the Rust frontend (`VLLM_USE_RUST_FRONTEND=1`);
- `--generation-config vllm`, with anti-loop sampling (temperature 1.0, top_p 0.95, top_k 20, presence_penalty 1.5,
  min_p 0.05);
- FP8 KV cache, a BF16 indexer KV cache, and Engram disk offload;
- Marlin MoE kernels;
- a default thinking budget of 65,536 tokens.

Two upstream patches run at container start. `serve.sh` downloads them from a pinned commit and checks their sha256;
they are not copied into this repository:

| Patch | Source | sha256 |
|---|---|---|
| `apply_dflash2_taps.py` (DFlash2 auxiliary hidden-state taps) | prestonlogan/Qwen4-35B-Single-DGX-Spark @5509c884 | `3b37d3ee…` |
| `apply_thinking_budget.py` (default thinking budget) | jtoberling/qwen4recipes @b32baf8d | `79222054…` |

## What we changed for setup D

1. **Weights.** We use the QAD checkpoint instead of RadixArk NVFP4. Its routed experts are NVFP4 trained with
   quantization-aware distillation. Attention, the shared experts and lm_head are packed MXFP8. The checkpoint is a
   standard ModelOpt `MIXED_PRECISION` checkpoint of about 32 GiB. These layers are already quantized, so the recipe's
   online `--quantization-config` override is dropped.
2. **`apply_lmhead_quant.py` (ours, in this folder).** This passes `quant_config` to `ParallelLMHead` in the Qwen4 model and
   MTP files, so the MXFP8 lm_head loads; the QAD README's runtime notes describe this. It is hash-checked against
   this image and is idempotent. The drafter shares the MXFP8 lm_head as-is, so `draft_lm_head_quantization` is dropped.
3. **MXFP8 kernels forced to Marlin (W8A16)** with `--kernel-config '{"linear_backend_per_quant":{"mxfp8":"marlin"}}'`.
   On GB10, vLLM otherwise picks FlashInfer CUTLASS W8A8, which ran at 79.6 tok/s single-request on our draft sweep
   against 107.0 for Marlin. Marlin also keeps 16-bit activations.
4. **Five draft tokens instead of seven.** With QAD weights, K=5 measured 114.3 / 328 tok/s (single request / eight at once)
   against 107.0 / 324 for K=7.

## Caveats

- The QAD checkpoint is marked work-in-progress by its publisher and has no published quality evaluation. Our only
  quality data is tool-eval-bench hardmode: 88 with thinking off and 90 with thinking high, from one run each.
- Setup D is about 10% slower than setup B on real coding (100.7 against 110.8 tok/s single request) because its
  attention and shared experts run at 8 bits instead of 4-bit weight-only. Its quality lead over B (88 against 86
  with thinking off) is within single-run noise.
- We found no one else on the NVIDIA forum running this exact combination as of December 16, 2026. The common
  community choice is RadixArk NVFP4 (setup B). NVIDIA published an official
  [`nvidia/Qwen4-35B-A3B-NVFP4`](https://huggingface.co/nvidia/Qwen4-35B-A3B-NVFP4) on December 14, which we have
  not tested.
- Memory: about 17 GiB stayed available on the Spark during the full suite, with `--gpu-memory-utilization 0.75`
  and a KV cache of 4.3M tokens.
