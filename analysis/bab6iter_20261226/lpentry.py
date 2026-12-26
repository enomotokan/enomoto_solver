"""純粋な LP の入口 (Model.solve、simplex・1T) で解く: python lpentry.py <作業木> <MPS> → 標準エラーに診断"""
import sys, time; from pathlib import Path
sys.path.insert(0, sys.argv[1] + "/python")
from enomoto_solver import benchmark_highs as bh
m = bh._read_our_model(Path(sys.argv[2]))[0]; t = time.time(); s = m.solve(lp_solver="simplex", threads=1, log=False); print("LPENTRY", s.get("status"), s.get("objective"), round(time.time() - t, 1), file=sys.stderr)
