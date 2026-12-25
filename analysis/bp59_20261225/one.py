"""bp59 を 1 回解いて JSON を 1 行出す (ログは標準エラー): python one.py スレッド数 種 [秒] [mps]。環境変数の札はそのまま渡す。真の最適は 17"""
import json, os, sys, time
from pathlib import Path
W = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(W / "scripts")); sys.path.insert(0, str(W / "python"))
th, seed = int(sys.argv[1]), sys.argv[2]; tl = float(sys.argv[3]) if len(sys.argv) > 3 else 120
f = Path(sys.argv[4]) if len(sys.argv) > 4 else W / "analysis/packalns_20261225/bp59.mps"
os.environ.update({"ENOMOTO_MIP_THREADS": str(th), "ENOMOTO_T_MIP_SEED": seed, "OPENBLAS_NUM_THREADS": "1", "ENOMOTO_MIP_LOG": "1"})
from enomoto_solver import benchmark_highs as bh
import run_miplib_benchmark as rb
m, *_ = rb._read_our_model_compat(bh, f)
t = time.perf_counter(); r = m.solve(None, True, tl, None, None, th)
print(json.dumps({"th": th, "seed": seed, "status": r["status"], "obj": r["objective"], "bound": r["best_bound"], "nodes": r["nodes"], "time": round(time.perf_counter() - t, 2), "wrong": r["best_bound"] is not None and r["best_bound"] > 17.5}))
