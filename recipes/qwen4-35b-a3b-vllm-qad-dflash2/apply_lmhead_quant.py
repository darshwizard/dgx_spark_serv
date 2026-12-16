"""Forward quant_config to ParallelLMHead in the Qwen4 (qwen4_exp) NVIDIA model and MTP files.

Needed for local-inference-lab/Qwen4-35B-A3B-NVFP4 (QAD), whose lm_head is packed MXFP8
(README "Runtime Notes"). Hash-checked against vllm/vllm-openai:qwen4 sha256:63a160da.
Idempotent: a second run on patched files is a no-op.
"""
import hashlib
import sys
from pathlib import Path

import vllm

BASE = Path(vllm.__file__).parent / "models" / "qwen4_exp" / "nvidia"
# Accepted md5s: stock image, and model.py after prestonlogan's apply_dflash2_taps.py (run first).
FILES = {
    "model.py": {"d70d62f4b3b3ec914cae9b3c493bb29a", "8156f0b67465013636be6daf7f7205f9"},
    "mtp.py": {"e502cebede4839a67280431e2cfd74cd"},
}
OLD = '                prefix=maybe_prefix(prefix, "lm_head"),\n'
NEW = ('                quant_config=self.quant_config,\n'
       '                prefix=maybe_prefix(prefix, "lm_head"),\n')

for name, md5s in FILES.items():
    p = BASE / name
    src = p.read_text()
    if "quant_config=self.quant_config,\n                prefix=maybe_prefix(prefix, \"lm_head\")" in src:
        print(f"{name}: already patched")
        continue
    got = hashlib.md5(src.encode()).hexdigest()
    if got not in md5s:
        sys.exit(f"{name}: unexpected md5 {got}, refusing to patch")
    if src.count(OLD) != 1:
        sys.exit(f"{name}: expected exactly one lm_head prefix line, found {src.count(OLD)}")
    p.write_text(src.replace(OLD, NEW))
    print(f"{name}: patched lm_head quant_config")
