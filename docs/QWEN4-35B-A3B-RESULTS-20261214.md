# Qwen4-35B-A3B on one DGX Spark: four setups compared (December 14, 2026)

We compared three community recipes and one variant of our own, each on a single DGX Spark (GB10, 121.7 GiB
unified memory). All four used the same test suite. Every number below is our own measurement unless it is marked
as a community claim. Each setup ran once, so treat quality differences of 2–3 points as noise.

## Setups

| | Engine | Weights | Drafter | Notes |
|---|---|---|---|---|
| **A**, "3-patch" ([Djordje-Stojanovic/dgx-spark-inferencetune](https://github.com/Djordje-Stojanovic/dgx-spark-inferencetune) @b3db979, forum 391368) | vLLM image `myllmbox/qwen4-35b-a3b-vllm` + 3 vLLM patches | kenwaylabs/Qwen4-35B-A3B-NVFP4-FP8-Attn @629eca16 | RadixArk DFlash2, K=7 | FP8 KV, Engram resident, temperature 1.0 / top_p 0.95 / top_k 20 |
| **B**, "stock vLLM agent" (arturo.lopez20, forum 391684) | stock `vllm/vllm-openai:qwen4` + 2 startup patches | RadixArk/Qwen4-35B-A3B-NVFP4 @7d83fac3 | RadixArk DFlash2, K=7 | Rust frontend, anti-loop sampling, Engram disk offload |
| **C**, Hyperflare | NVIDIA flare v0.7.4 (native binary, AOT-compiled "core") | local-inference-lab/Qwen4-35B-A3B-NVFP4, `gb10` core (QAD) | built-in MTP head (up to 7 drafts) | flare sizes the KV cache to nearly all memory (82 GiB, 7.9M tokens) |
| **D**, ours ([recipe](../recipes/qwen4-35b-a3b-vllm-qad-dflash2/)) | B's stock image and patches + lm_head patch | local-inference-lab/Qwen4-35B-A3B-NVFP4 @79ff2f57 (QAD, MXFP8 attention) | RadixArk DFlash2, K=5 | MXFP8 linears on Marlin (W8A16) |
| Baseline (December 4) | plain vLLM, no drafting | RadixArk NVFP4 | none | first-round reference |

## Results

The test suite is in [scripts/benchmark-suite](../scripts/benchmark-suite):
- **Quality:** tool-eval-bench 3.0.1.dev9 hardmode, 104 scenarios, 208 points, seed 42, thinking off and then high.
- **Speed:** llama-benchy 0.4.1.dev1, 2,048-token prompt, 128-token output, thinking off.
- **"Forum points":** the same tool with prefix caching on, at depth 0 and at 100K tokens of context.
- **Real coding:** six long coding answers with thinking on (`loopcheck.py`), run one at a time and then six at once.

| | A | B | C | **D** | Baseline |
|---|---|---|---|---|---|
| Hardmode, thinking off | 80 | 86 | 85 | **88** | 83 |
| Hardmode, thinking high | 90 | 88 | 90 | 90 | 90 |
| Random text, 1 request (tok/s), at depth 0 / 4K / 8K | 63 / 56 / 52 | 67 / 58 / 46 | 83 / 54 / 56 | 80 / 78 / 45 | 38 (depth 0) |
| Random text, 8 at once (total tok/s), depth 0 | 183 | 181 | 181 | 212 | – |
| Forum points, 1 / 10 at once (tok/s), depth 0 | 100 / 176 | 64 / 206 | 76 / 260 | 78 / 203 | – |
| Forum points, 1 / 10 at once (tok/s), at 100K context | 60 / 129 | 80 / 150 | 71 / 101 | 55 / 142 | – |
| **Real coding, 1 request, median (tok/s)** | 116.2 | 110.8 | **121.3** | 100.7 | – |
| Real coding, 6 at once (total tok/s) | 170 | **206** | 169 | 187 | – |
| Answers that hit the cap / worst loop score | 0 / 0.065 | 0 / 0.047 | 0 / 0.052 | 0 / 0.04 | – |
| Prompt processing (tok/s) | ~2.9–3.3K | ~4.6–6K | slow under load: 10×100K took 151 s to first token | ~3.6–4.4K | – |
| Lowest free memory during the suite | 21.4 GiB | 19.6 GiB | 4.5 GiB | 17.1 GiB | – |
| KV cache (tokens) | 2.67M | 3.98M | 7.88M | 4.30M | – |

Random-text throughput understates speculative decoding, because drafts are accepted far less often on random
text. Compare speeds using the real-coding rows.

### Draft and kernel sweep (all on the same Spark)

`specsweep.py` runs the six coding tasks with thinking off and a 1,536-token cap. "1 request" is the median of
running them one at a time; "8 at once" is total throughput. "Accepted" is accepted draft tokens per verify step.

| Setup | 1 request (tok/s) | 8 at once (tok/s) | Accepted (1 request) | KV tokens |
|---|---|---|---|---|
| A, DFlash2 K7 | 131.5 | 357 | 3.06 | 2.67M |
| B, DFlash2 K7 | 131.0 | 354 | 2.81 | 3.98M |
| QAD, DFlash2 K7, MXFP8 auto (FlashInfer CUTLASS W8A8) | 79.6 | 273 | 2.96 | 4.03M |
| QAD, DFlash2 K7, MXFP8 Marlin (W8A16) | 107.0 | 324 | 2.72 | 4.06M |
| QAD, DFlash2 K7, MXFP8 b12x | 111.0 | 302 | 2.76 | 3.19M |
| QAD, MTP K3, Marlin | 77.2 | 243 | 1.54 | 4.27M |
| QAD, MTP K5, Marlin | 61.8 | 194 | 1.54 | – |
| **QAD, DFlash2 K5, Marlin (= D)** | **114.3** | **328** | 2.52 | 4.30M |

## What we did differently, and what we learned

- **We tested the QAD weights on stock vLLM.** Until then they had only been run inside Hyperflare cores (setup C).
  They need one small patch so the MXFP8 lm_head gets its quantization config. With it they load in the stock Qwen4
  image.
- **The MXFP8 kernel choice matters a lot on GB10.** vLLM's automatic choice (FlashInfer CUTLASS W8A8) was 26%
  slower single-request than Marlin W8A16. Marlin also keeps 16-bit activations; low-precision activations during
  decode raise KL divergence in other engines' reports.
- **vLLM's MTP drafting is much weaker than DFlash2 on this model.** It accepted 1.54 tokens per step against 2.5–3.1,
  and the QAD checkpoint's MTP experts are only post-training quantized. Hyperflare's fast MTP speed comes from its
  own runtime, not from the MTP head.
- **QAD's 8-bit attention and shared experts cost about 13% single-request and 7% at eight requests** against B, which
  runs those layers as 4-bit weight-only. With these weights, five draft tokens beat seven.
- **D had the best thinking-off quality score (88) of the Qwen4 setups**, but the lead over B (86) is within the noise
  of a single run. With thinking high, everything landed at 88–90.
- **Hyperflare (C) is fastest for one request but sizes its KV cache to nearly all memory.** It left 4.5 GiB free for
  the whole run, and ten concurrent 100K-context requests prefilled very slowly.
- **A is lightest on memory** (21 GiB free) and close behind on speed, but scored lowest with thinking off (80).
- **None of the setups looped or hit the output cap** on the long coding answers. All used temperature 1.0,
  top_p 0.95 and top_k 20; B and D also used presence_penalty 1.5 and min_p 0.05.

## Our numbers against the recipe authors' claims

| Setup | Author's claim | Our forum-point measurement |
|---|---|---|
| A (Djordje) | 100.2 tok/s for 1 request, 284 for 10 at once, 85 at 100K; KL divergence 0.0247 vs BF16 | 100 for 1 request, 176 for 10 at once, 60 at 100K |
| B (arturo) | 96 tok/s for 1 request, 354 for 10 at once, 106 at 100K | 64 for 1 request, 206 for 10 at once, 80 at 100K |
| C (Hyperflare community report) | 95 tok/s for 1 request, 209 for 4 at once, 315 for 8 at once | 83 for 1 request (standard test), 260 for 10 at once |

Single-request speed matches the claims for A. For B, and for concurrent and long-context speed in general, our
numbers are lower. Prompt content, prefix-cache hits and temperature all change how many drafts get accepted, so
authors' benchmarks are not directly comparable.

## Context from the NVIDIA forum (community claims, December 13–16, 2026; not verified here)

- RadixArk NVFP4 (as in setup B) is the community default: about 49.5K Hugging Face downloads, against about 8K for
  the QAD repo. We found no other report of setup D's exact combination.
- NVIDIA published an official [`nvidia/Qwen4-35B-A3B-NVFP4`](https://huggingface.co/nvidia/Qwen4-35B-A3B-NVFP4) on
  December 14:
  - routed experts NVFP4 W4A4, the 20.5B n-gram table FP8, the rest BF16, 46.9 GB in total;
  - its card reports parity with BF16 (GPQA Diamond 86.7 vs 86.5; Terminal-Bench 2.1 85.7 vs 83.7), measured on GB300;
  - not yet tested on a Spark by us.
- Overthinking and "let me write it…" loops are the main complaint from users running Qwen4 as their main model.
  The usual fix is temperature 1.0, top_p 0.95, top_k 20, plus presence_penalty 0.2–0.4, or thinking off for simple
  turns.
- Custom engines claim higher speeds: veloGB10 v0.8.6 claims 156 tok/s on code with a 3.35 bpw pack, and a Rust
  engine claims about 190 tok/s. An earlier independent quality comparison on the forum found custom fast engines
  losing noticeably to vLLM NVFP4.

## Recommendation

- **For general use, B is the safer default.** It is the well-trodden community path, about 10% faster than D on
  real coding, best for concurrent coding, and leaves 19.6 GiB free.
- **D is worth it if you want the QAD weights**, which are distilled rather than plain post-training quantized, on
  stock vLLM. Its quality edge is not established by our single run.
- **Next to test:** NVIDIA's official NVFP4 checkpoint in recipe B.
