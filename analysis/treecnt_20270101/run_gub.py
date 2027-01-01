"""A: gub.py を 4 本並べて回す。python3 run_gub.py <置き場> <count|tree> <種> <秒> [問題 ...]。結果は gub_<形>.jsonl、続きから回る。"""
import json, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from common import D, mark
from probs import ALL
S, mode, seed, secs = Path(sys.argv[1]).resolve(), sys.argv[2], int(sys.argv[3]), sys.argv[4]; P = sys.argv[5:] or ALL; OUT = D / f"gub_{mode}.jsonl"; mark("A " + mode)
done = {(r["problem"], r["seed"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
def one(p):
    if (p, seed) in done or not (S / f"{p}_t0_info.json").exists(): return
    try: r = subprocess.run([sys.executable, str(D / "gub.py"), p, str(S / f"{p}_t0"), str(OUT), mode, str(seed), secs], capture_output=True, text=True, timeout=float(secs) * 4 + 300, env=os.environ | {"OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"}); e = r.stderr[-300:]
    except subprocess.TimeoutExpired: e = "時間切れ"
    print(p, seed, e or "ok", flush=True)
with ThreadPoolExecutor(4) as ex: list(ex.map(one, P))
