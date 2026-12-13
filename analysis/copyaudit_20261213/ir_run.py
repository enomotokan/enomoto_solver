# 1 問をノード数の上限で解く (valgrind の命令数の比べ用): ir_run.py <MPS> <ノード上限> <スレッド数>
# PYTHONPATH で比べたい版の python/ を指す。時間の上限は付けない。
import sys, json, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import run_miplib_benchmark as rb
from enomoto_solver import benchmark_highs as bh
m, _, _, _ = rb._read_our_model_compat(bh, Path(sys.argv[1]))
t = time.perf_counter()
r = m.solve(None, False, None, None, int(sys.argv[2]), int(sys.argv[3]))
print(json.dumps({"status": r["status"], "objective": r["objective"], "bound": r["best_bound"],
                  "nodes": r["nodes"], "time": time.perf_counter() - t}))
