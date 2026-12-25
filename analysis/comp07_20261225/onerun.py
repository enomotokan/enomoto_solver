"""1 問を 1 回解いて JSON を 1 行出す (ログは標準エラー): python onerun.py 問題 スレッド数 種 [秒]"""
import json, os, sys, time
from pathlib import Path
W = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(W / "scripts"))
nm, th, seed = sys.argv[1], int(sys.argv[2]), sys.argv[3]; tl = float(sys.argv[4]) if len(sys.argv) > 4 else 600
os.environ.update({"ENOMOTO_MIP_THREADS": str(th), "ENOMOTO_T_MIP_SEED": seed, "OPENBLAS_NUM_THREADS": "1", "ENOMOTO_MIP_LOG": "1"})
import run_miplib_benchmark as rb
from enomoto_solver import benchmark_highs as bh
m, *_ = rb._read_our_model_compat(bh, rb.fetch(nm, W / ".miplib_cache"))
t = time.perf_counter(); r = m.solve(None, True, tl, None, None, th)
print(json.dumps({"name": nm, "th": th, "seed": seed, "status": r["status"], "obj": r["objective"], "bound": r["best_bound"], "nodes": r["nodes"], "time": round(time.perf_counter() - t, 2)}))
