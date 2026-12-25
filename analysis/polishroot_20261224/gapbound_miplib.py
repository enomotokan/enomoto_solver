"""MIPLIB の数問をギャップ 0・1e-4・1e-2・0.05 で解き、状態・値・下界・ギャップ・ノードを 1 行ずつ書く (README 19 節)。
    PYTHONPATH=python python3 gapbound_miplib.py 出力 スレッド 時間 問題..."""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import run_miplib_benchmark as rb
from enomoto_solver import benchmark_highs as bh
out, T, tl = sys.argv[1], int(sys.argv[2]), float(sys.argv[3])
with open(out, "w") as f:
    for n in sys.argv[4:]:
        for g in (0.0, 1e-4, 1e-2, 0.05):
            m = rb._read_our_model_compat(bh, ROOT / f".miplib_cache/{n}.mps")[0]
            r = m.solve(None, False, tl, g, None, T)
            print(json.dumps([n, g, r["status"], r["objective"], r["best_bound"], r["mip_gap"], r["nodes"], r["root_bound"]]), file=f, flush=True)
