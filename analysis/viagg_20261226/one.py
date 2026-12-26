"""1 問を解く: one.py MPS 秒。scripts/run_miplib_benchmark.py の --worker-ours は標準エラーを別のスレッドで中継するので、診断が
直後にプロセスを終えると最後の行が失われることがある (初めの回で起きた)。ここでは中継しない"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import run_miplib_benchmark as rb
from enomoto_solver import benchmark_highs as bh
m, *_ = rb._read_our_model_compat(bh, Path(sys.argv[1]))
r = m.solve(None, False, float(sys.argv[2]), None, None, 1)
print("DONE", getattr(r, "status", None), getattr(r, "objective_value", None))
