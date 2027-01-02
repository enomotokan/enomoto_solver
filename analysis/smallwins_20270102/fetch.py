"""手伝いの台の問題を取る: python3 fetch.py <台番号> → /home/user/mps_bench/<名>.mps (段 3b・段 4 の自分の分と、setup_check.py の分)。最後の行が ENDATA かは取る側 (run_miplib_benchmark.fetch) が見る。"""
import glob, json, os, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
H = Path(__file__).resolve().parent; sys.path.insert(0, str(H.parent.parent / "scripts")); import run_miplib_benchmark as rb
import setup_check
P = {j[0] for f in glob.glob(f"{H}/jobs*_m{sys.argv[1]}*.json") for j in json.load(open(f))} | {p for p, _ in setup_check.pick()}
def g(p):
    for _ in range(4):
        try: rb.fetch(p, Path("/home/user/mps_bench")); return None
        except Exception as e: err = repr(e)
    return p, err
with ThreadPoolExecutor(4) as ex: bad = [r for r in ex.map(g, sorted(P)) if r]
print("問題", len(P), "取れなかった", bad)
