"""supportcase33 の 1T 退化の調べ: 1 回解いて結果の辞書 (大きな配列を除く) を JSON で 1 行出す。
PYTHONPATH で版 (作業木の python/) を切り替える。使い方: python worker.py <mps> <秒> <スレッド>"""
import json, sys, time
from pathlib import Path
import enomoto_solver
from enomoto_solver import benchmark_highs as bh
sys.path.insert(0, str(Path(enomoto_solver.__file__).resolve().parents[2] / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402

m, _, _, _ = rb._read_our_model_compat(bh, Path(sys.argv[1]))
t = time.perf_counter()
r = m.solve(None, False, float(sys.argv[2]), None, None, int(sys.argv[3]))
t = time.perf_counter() - t
out = {k: v for k, v in dict(r).items() if not isinstance(v, (list, tuple, dict)) or len(v) < 50}
out["time"] = t
out["solver_file"] = enomoto_solver.__file__
print(json.dumps(out, default=str))
