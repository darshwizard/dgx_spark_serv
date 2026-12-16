#!/bin/bash
# Standard model test suite (round 2, 2026-12-14). Same core protocol as 2026-11/12 runs so scores compare:
#   tool-eval-bench 3.0.1.dev9 --hardmode --seed 42 (thinking off, then thinking high)
#   llama-benchy 0.4.1.dev1 pp2048 tg128 depth 0/4096/8192 c1/2/4/8, 3 runs + 1 warmup, thinking off, seed 42
# Additions in round 2:
#   probe.py      checks the think-off/think-on request bodies really toggle reasoning (aborts if not)
#   forum points  llama-benchy pp2048 tg128 depth 0 and 100000, c1 and c10, prefix caching (Spark Arena style)
#   loopcheck.py  six long coding answers, thinking on, server default sampling: loops, cap hits, real decode
#   memwatch      host free-memory log every 5 s for the whole run (unified memory: the real risk)
#   meta/         /v1/models, tool commits, server description file
# usage: run-suite.sh RUN_DIR URL MODEL TOKENIZER_DIR HOST_SSH [SERVER_INFO_FILE]
#   HOST_SSH: "local" when the server runs on this machine, otherwise an ssh target for memwatch
# env: THINK_OFF (JSON, default vLLM chat_template_kwargs enable_thinking=false)
#      THINK_ON  (JSON, default chat_template_kwargs reasoning_effort=high, as in the 2026-12-04 think runs)
#      SKIP      (space-separated steps to skip: probe quality-off quality-on bench-std bench-forum loop)
set -u
RUN="$1"; URL="$2"; MODEL="$3"; TOK="$4"; HOST="$5"; INFO="${6:-}"
[ -z "${THINK_OFF:-}" ] && THINK_OFF='{"chat_template_kwargs":{"enable_thinking":false}}'
[ -z "${THINK_ON:-}" ] && THINK_ON='{"chat_template_kwargs":{"reasoning_effort":"high"}}'
SKIP=" ${SKIP:-} "
# BENCH_TOOLS: folder holding venv/ (tool-eval-bench + llama-benchy installed), tool-eval-bench/ and llama-benchy/ checkouts
T=${BENCH_TOOLS:?set BENCH_TOOLS}; V=$T/venv/bin; S=$(cd "$(dirname "$0")" && pwd)
BOOK=https://gutenberg.pglaf.org/1/6/6/1661/1661-0.txt
mkdir -p "$RUN/meta"; cd "$RUN"
log() { echo "$(date -u +%FT%TZ) $*" | tee -a status.txt; }
skip() { [[ "$SKIP" == *" $1 "* ]]; }

# metadata
date -u > started.txt
curl -s -m 10 "$URL/v1/models" > meta/models.json
{ echo "url=$URL model=$MODEL host=$HOST"; echo "THINK_OFF=$THINK_OFF"; echo "THINK_ON=$THINK_ON"
  git -C $T/tool-eval-bench log -1 --format='tool-eval-bench %H'; git -C $T/llama-benchy log -1 --format='llama-benchy %H'; } > meta/suite.txt
[ -n "$INFO" ] && cp "$INFO" meta/server-info.txt

# memwatch (host free memory, 5 s)
MW='while true; do echo "$(date -u +%FT%TZ) $(free -m | awk "/Mem:/{print \$3, \$4, \$7}")"; sleep 5; done'
if [ "$HOST" = local ]; then bash -c "$MW" > memwatch.log 2>&1 & else ssh -o BatchMode=yes "$HOST" "$MW" > memwatch.log 2>&1 & fi
MWPID=$!; trap 'kill $MWPID 2>/dev/null' EXIT
echo "# utc used_MiB free_MiB available_MiB" > memwatch.head

if ! skip probe; then
  $V/python $S/probe.py "$URL" "$MODEL" "$THINK_OFF" "$THINK_ON" probe.json > probe.log 2>&1
  rc=$?; log "probe exit $rc ($(tail -n 1 probe.log))"
  [ $rc -ne 0 ] && { log "ABORT: thinking toggle not verified; fix THINK_OFF/THINK_ON"; exit 3; }
fi

if ! skip quality-off; then
  if [ "$THINK_OFF" = '{"chat_template_kwargs":{"enable_thinking":false}}' ]; then OFFARGS=(--no-think); else OFFARGS=(--backend-kwargs "$THINK_OFF"); fi
  $V/tool-eval-bench run --base-url "$URL" --model "$MODEL" --hardmode --seed 42 "${OFFARGS[@]}" --timeout 600 \
    --no-live --output-dir "$RUN/quality-nothink" > quality-nothink.log 2>&1
  log "quality-nothink exit $?"
fi

if ! skip quality-on; then
  $V/tool-eval-bench run --base-url "$URL" --model "$MODEL" --hardmode --seed 42 --backend-kwargs "$THINK_ON" \
    --timeout 900 --no-live --output-dir "$RUN/quality-think" > quality-think.log 2>&1
  log "quality-think exit $?"
fi

BENCHY() { $V/python -c "import numpy as np;np.random.seed(42);from llama_benchy.__main__ import main;main()" \
  --base-url "$URL/v1" --model "$MODEL" --tokenizer "$TOK" --book-url $BOOK --pp 2048 --tg 128 --exact-tg \
  --runs 3 --warmup-runs 1 --extra-body seed=42 --format json "$@"; }
mapfile -t EB < <($V/python $S/extra_body.py "$THINK_OFF")

if ! skip bench-std; then
  BENCHY --depth 0 4096 8192 --concurrency 1 2 4 8 "${EB[@]}" --save-result "$RUN/throughput.json" > throughput.log 2>&1
  log "throughput exit $?"
fi
if ! skip bench-forum; then
  BENCHY --depth 0 100000 --concurrency 1 10 --enable-prefix-caching "${EB[@]}" \
    --save-result "$RUN/throughput-forum.json" > throughput-forum.log 2>&1
  log "throughput-forum exit $?"
fi
if ! skip loop; then
  $V/python $S/loopcheck.py "$URL" "$MODEL" "$THINK_ON" "$RUN" > loopcheck.log 2>&1
  log "loopcheck exit $?"
fi
$V/python $S/summarize.py "$RUN" > SUMMARY-auto.md 2>summarize.err; log "summary exit $?"
date -u > finished.txt
