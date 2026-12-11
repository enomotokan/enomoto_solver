"""cachegrind 用の駆動: 1 問を 1 スレッド・ノードの上限つきで解く (cachegrind は 50〜100 倍遅いので、ノードで止める)。
使い方: valgrind --tool=cachegrind --cache-sim=yes --branch-sim=yes python3 cg.py 問題.mps ノード上限 秒"""
import json, sys, time
from pathlib import Path
from enomoto_solver import benchmark_highs as bh

m, _, _, _ = bh._read_our_model(Path(sys.argv[1]))
t = time.perf_counter()
r = m.solve(None, False, float(sys.argv[3]), None, int(sys.argv[2]), 1)
print(json.dumps({"status": r["status"], "nodes": r["nodes"], "time": time.perf_counter() - t}))
