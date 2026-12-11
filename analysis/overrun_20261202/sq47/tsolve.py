import sys, time, os
sys.path.insert(0, "scripts")  # リポジトリの根で走らせる
import run_miplib_benchmark as rb
from pathlib import Path
from enomoto_solver import benchmark_highs as bh
m, *_ = rb._read_our_model_compat(bh, Path(sys.argv[1]))
t0 = time.perf_counter(); sys.stderr.write(f"PY before solve {time.time():.3f}\n"); sys.stderr.flush()
r = m.solve(None, False, float(sys.argv[2]), None, None, int(sys.argv[3]))
t1 = time.perf_counter(); sys.stderr.write(f"PY after solve {time.time():.3f} dt {t1-t0:.3f}\n"); sys.stderr.flush()
del m
t2 = time.perf_counter(); sys.stderr.write(f"PY after del {t2-t1:.3f}\n")
