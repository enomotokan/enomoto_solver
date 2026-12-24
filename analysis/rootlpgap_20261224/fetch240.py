"""240 問 (probs240.json) の MPS を取得する。python3 fetch240.py"""
import json, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
M = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(M / "scripts"))
import run_miplib_benchmark as rb
P = json.load(open("probs240.json"))  # rel240f_20261223 の res_*.jsonl に出る 240 問

def f(p):
    for _ in range(3):
        try: rb.fetch(p, M / ".miplib_cache"); return None
        except Exception as e: err = f"{p}: {e}"
    return err
if __name__ == "__main__":
    print(len(P), P[:4], "sorrell3" in P, "milo-v12-6-r2-40-1" in P, flush=True)
    for p in ("sorrell3", "milo-v12-6-r2-40-1"): print(f(p), flush=True)
    with ThreadPoolExecutor(4) as ex: print([e for e in ex.map(f, P) if e])
