"""comp07-2idx を 1 回解いてログを標準エラーに出す: python logrun.py スレッド数 種 [秒] (環境変数の ENOMOTO_* はそのまま渡す)"""
import json, os, sys, time
from pathlib import Path
W = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(W / "scripts"))
th, seed = int(sys.argv[1]), sys.argv[2]; tl = float(sys.argv[3]) if len(sys.argv) > 3 else 600
os.environ.update({"ENOMOTO_MIP_THREADS": str(th), "ENOMOTO_T_MIP_SEED": seed, "OPENBLAS_NUM_THREADS": "1", "ENOMOTO_MIP_LOG": "1", "ENOMOTO_MIP_PRELCG_DIAG": "1", "ENOMOTO_MIP_TRACE_INC": "1"})
import run_miplib_benchmark as rb
from enomoto_solver import benchmark_highs as bh
m, *_ = rb._read_our_model_compat(bh, rb.fetch("comp07-2idx", W / ".miplib_cache"))
t = time.perf_counter(); r = m.solve(None, True, tl, None, None, th)
print(json.dumps({"th": th, "seed": seed, "status": r["status"], "obj": r["objective"], "bound": r["best_bound"], "nodes": r["nodes"], "time": round(time.perf_counter() - t, 2), "root_bound": r.get("root_bound")}))
