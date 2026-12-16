#!/usr/bin/env bash
# Qwen4-35B-A3B on one DGX Spark: stock vLLM Qwen4 image + QAD NVFP4 weights + DFlash2 drafter (our "setup D").
# Derived from arturo.lopez20's "stock vLLM agent" recipe (NVIDIA forum topic 391684, 2026-12-09); see README.md.
#
# usage: ./serve.sh start|stop|logs [N]|render
# env knobs (defaults = setup D, measured 2026-12-14):
#   WEIGHTS=qad|radixark   qad      = local-inference-lab/Qwen4-35B-A3B-NVFP4 @79ff2f57 (QAD experts, MXFP8 attn/lm_head)
#                          radixark = RadixArk/Qwen4-35B-A3B-NVFP4 @7d83fac3 (= the original recipe, our "setup B")
#   SPEC=dflash|mtp        drafter: RadixArk/Qwen4-35B-A3B-Dflash2 @cb9d9b21, or the checkpoint's built-in MTP head
#   K=<n>                  draft tokens (default 5 for qad+dflash, 7 for radixark+dflash, 3 for mtp)
#   MXFP8_BACKEND=<b>      qad only, default marlin (W8A16). Unset with MXFP8_BACKEND= to let vLLM pick (CUTLASS W8A8, slower on GB10)
#   PORT (8000)  NAME (qwen4)  HF_HOME_DIR (~/.cache/huggingface)  MODS_DIR (./mods)
# Weights and drafter must already be in HF_HOME_DIR (the container runs with HF_HUB_OFFLINE=1):
#   hf download local-inference-lab/Qwen4-35B-A3B-NVFP4 --revision 79ff2f57e1debb9133b79db88fccacb63019268c
#   hf download RadixArk/Qwen4-35B-A3B-Dflash2 --revision cb9d9b21871526620506c9a6fb4d3f5ffff1bdc7
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
NAME=${NAME:-qwen4}
PORT=${PORT:-8000}
HF_HOME_DIR=${HF_HOME_DIR:-$HOME/.cache/huggingface}
MODS_DIR=${MODS_DIR:-$HERE/mods}
IMAGE=vllm/vllm-openai@sha256:63a160daa7b2c7eac713d2097c6d84d52d4ccf9a935788acdd610a563d39d286   # vllm/vllm-openai:qwen4
DRAFT=/root/.cache/huggingface/hub/models--RadixArk--Qwen4-35B-A3B-Dflash2/snapshots/cb9d9b21871526620506c9a6fb4d3f5ffff1bdc7
WEIGHTS=${WEIGHTS:-qad}
SPEC=${SPEC:-dflash}
if [ "$SPEC" = mtp ]; then K=${K:-3}; elif [ "$WEIGHTS" = qad ]; then K=${K:-5}; else K=${K:-7}; fi

# Upstream patches, pinned by commit and checked by sha256 (not vendored here).
TAPS_URL=https://raw.githubusercontent.com/prestonlogan/Qwen4-35B-Single-DGX-Spark/5509c884b65fa7b12868db143a758c9ba4d4b0eb/tools/apply_dflash2_taps.py
TAPS_SHA=3b37d3eebf3c3d8fa4cd179b10a352fb749534f9b28bf8679408ec942e109f5b
BUDGET_URL=https://raw.githubusercontent.com/jtoberling/qwen4recipes/b32baf8d80faa5e276765e47304cec33c0dfd9bb/2026-12-09_Qwen4_RadixArk_fast/mods/qwen4-thinking-budget/apply_thinking_budget.py
BUDGET_SHA=792220547a4464329d409882b4b84983b0ad5a9b21e6d018c1bda87e7cd47ab8

if [ "$WEIGHTS" = qad ]; then
  SNAP=/root/.cache/huggingface/hub/models--local-inference-lab--Qwen4-35B-A3B-NVFP4/snapshots/79ff2f57e1debb9133b79db88fccacb63019268c
  SERVED=${SERVED:-Qwen4-35B-A3B-QAD}
  PATCH3="python3 /mods/apply_lmhead_quant.py"       # forward quant_config to the MXFP8 lm_head
  B=${MXFP8_BACKEND-marlin}
  QOVR=""; [ -n "$B" ] && QOVR="--kernel-config '{\"linear_backend_per_quant\":{\"mxfp8\":\"$B\"}}'"
  DHEAD=""                                           # drafter shares the MXFP8 lm_head as-is
else
  SNAP=/root/.cache/huggingface/hub/models--RadixArk--Qwen4-35B-A3B-NVFP4/snapshots/7d83fac3c8f038eebf69d6373e332853fb5001a7
  SERVED=${SERVED:-Qwen4-35B-A3B-NVFP4}
  PATCH3=":"
  QOVR="--quantization-config '{\"targets\": {\"re:.*\\\\.linear_attn\\\\.(in_proj_qkvz|out_proj)\$\": \"nvfp4_weight_only\", \"re:.*\\\\.mlp\\\\.shared_expert\\\\.(gate_up_proj|down_proj)\$\": \"nvfp4_weight_only\", \"re:.*\\\\.self_attn\\\\.(qkv_proj|o_proj)\$\": \"fp8_per_channel\"}}'"
  DHEAD='"draft_lm_head_quantization":"fp8",'
fi
if [ "$SPEC" = mtp ]; then
  SPECCFG="{\"method\":\"mtp\",\"num_speculative_tokens\":$K}"
else
  SPECCFG="{\"method\":\"dflash\",\"model\":\"$DRAFT\",\"num_speculative_tokens\":$K,\"draft_sample_method\":\"probabilistic\",\"rejection_sample_method\":\"block\",\"kv_cache_dtype\":\"bfloat16\",$DHEAD\"quantization_config\":{\"targets\":{\"re:.*\\\\.mlp\\\\.(gate_up_proj|down_proj)\$\":\"nvfp4_weight_only\",\"re:.*\\\\.fc\$\":\"nvfp4_weight_only\"}}}"
fi

inner() {
  cat <<EOF
set -e
python3 /mods/apply_dflash2_taps.py
python3 /mods/apply_thinking_budget.py
$PATCH3
exec vllm serve $SNAP --served-model-name $SERVED --host 0.0.0.0 --port 8000 --trust-remote-code \\
  --dtype bfloat16 --kv-cache-dtype fp8 --gpu-memory-utilization 0.75 \\
  --max-model-len 262144 --max-num-seqs 16 \\
  --enable-auto-tool-choice --tool-call-parser qwen4 --reasoning-parser qwen4 \\
  --attention-config.indexer_kv_dtype bf16 \\
  --engram-config '{"disk_offload": true}' --disable-flashinfer-autotune \\
  $QOVR \\
  --enable-prefix-caching --moe-backend marlin \\
  --generation-config vllm \\
  --override-generation-config '{"temperature":1.0,"top_p":0.95,"top_k":20,"presence_penalty":1.5,"min_p":0.05}' \\
  --max-num-batched-tokens 32768 --enable-chunked-prefill \\
  --compilation-config '{"cudagraph_mode":"FULL_AND_PIECEWISE"}' \\
  --mamba-ssm-cache-dtype bfloat16 --block-size 2304 \\
  --speculative-config '$SPECCFG' \\
  --default-chat-template-kwargs '{"reasoning_effort":"xhigh"}'
EOF
}

fetch() {  # url sha dest
  [ -f "$3" ] && echo "$2  $3" | sha256sum -c --quiet - && return
  curl -fsSL "$1" -o "$3"; echo "$2  $3" | sha256sum -c --quiet - || { rm -f "$3"; echo "checksum mismatch: $1" >&2; exit 1; }
}

case "${1:-}" in
render) inner ;;
start)
  mkdir -p "$MODS_DIR"
  fetch "$TAPS_URL" "$TAPS_SHA" "$MODS_DIR/apply_dflash2_taps.py"
  fetch "$BUDGET_URL" "$BUDGET_SHA" "$MODS_DIR/apply_thinking_budget.py"
  cp "$HERE/apply_lmhead_quant.py" "$MODS_DIR/"
  inner > "$MODS_DIR/inner.sh"
  docker rm -f "$NAME" >/dev/null 2>&1 || true
  docker run -d --name "$NAME" --gpus all --ipc=host --shm-size 16g -p "$PORT:8000" \
    -v "$HF_HOME_DIR:/root/.cache/huggingface" -v "$MODS_DIR:/mods:ro" \
    -e HF_HUB_OFFLINE=1 -e VLLM_USE_RUST_FRONTEND=1 -e QWEN4_DEFAULT_THINKING_BUDGET=65536 \
    -e VLLM_NO_USAGE_STATS=1 -e DO_NOT_TRACK=1 \
    --entrypoint bash "$IMAGE" /mods/inner.sh
  echo "started $NAME on port $PORT (first start compiles for several minutes; watch: $0 logs)"
  ;;
stop) docker rm -f "$NAME" ;;
logs) docker logs --tail "${2:-80}" "$NAME" 2>&1 ;;
*) echo "usage: [WEIGHTS=qad|radixark SPEC=dflash|mtp K=n MXFP8_BACKEND=b] $0 start|stop|logs [N]|render"; exit 1 ;;
esac
