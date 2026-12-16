#!/usr/bin/env python3
"""Turn a JSON object into llama-benchy --extra-body KEY=JSON arguments, one per line."""
import json, sys

for k, v in json.loads(sys.argv[1]).items():
    print("--extra-body")
    print(f"{k}={json.dumps(v, separators=(',', ':'))}")
