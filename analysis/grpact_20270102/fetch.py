"""256 問と、調整に使っていない 100 問 (formgen の sets.json) を .miplib_cache に取る: python3 fetch.py"""
import json, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
H = Path(__file__).resolve().parent; W = H.parents[1]; sys.path.insert(0, str(W / "scripts")); import run_miplib_benchmark as rb
s = json.load(open(W / "analysis/formgen_20270102/sets.json"))
def g(p):
    err = ""
    for _ in range(4):
        try: rb.fetch(p, W / ".miplib_cache"); return None
        except Exception as e: err = repr(e)
    return p, err
with ThreadPoolExecutor(6) as ex: bad = [r for r in ex.map(g, s["used"] + s["hold"]) if r]
print("取れなかった", bad)
