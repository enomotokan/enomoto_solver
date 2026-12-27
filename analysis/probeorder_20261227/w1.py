"""1 問を解くだけの実行役 (run_miplib_benchmark の --worker-ours は標準エラーを中継するスレッドがあり、DEBUG_PRETIME=stop の終わりの行を落とすことがある)"""
import json, sys; from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts")); import run_miplib_benchmark as b
from enomoto_solver import benchmark_highs as bh
m = b._read_our_model_compat(bh, Path(sys.argv[1]))[0]; r = m.solve(None, False, 120.0, None, None, 1)
print(json.dumps({k: r[k] for k in ("status", "objective")}))
