"""同じプロセスで 4 つの求解を並行させても答えが変わらないか: python3 conc.py 件数 始めの種 スレッド"""
import sys, threading, importlib.util
sp = importlib.util.spec_from_file_location("f", "/home/user/es_bd/scripts/mip_fuzz_rootbd.py"); f = importlib.util.module_from_spec(sp); sp.loader.exec_module(f)
from enomoto_solver import Model
N, st, th = map(int, sys.argv[1:4]); inf = float("inf")
def build(sd):
    V, c, off, mx, R = f.gen(sd); m = Model(); sg = -1 if mx else 1; x = [m.add_variable(int if i else float, a, b) for a, b, i in V]
    for r, a, b in R:
        e = sum(float(v) * x[j] for j, v in r.items()); m.add_constraint(e == a if a == b else e >= a if a > -inf else e <= b)
    m.set_objective(sum(sg * a * x[j] for j, a in enumerate(c)) + off, "maximize" if mx else "minimize"); return m
def sol(sd): s = build(sd).solve(mip_rel_gap=0.0, threads=th, log=False); return s.status, s.objective
A, B = {}, {}
for sd in range(st, st + N): A[sd] = sol(sd)
def w(k):
    for sd in range(st + k, st + N, 4): B[sd] = sol(sd)
T = [threading.Thread(target=w, args=(k,)) for k in range(4)]; [t.start() for t in T]; [t.join() for t in T]
bad = [(sd, A[sd], B.get(sd)) for sd in A if sd not in B or A[sd][0] != B[sd][0] or (A[sd][1] is not None and abs(A[sd][1] - B[sd][1]) > 1e-6 * max(1, abs(A[sd][1])))]; print("並行", th, "T", N, "bad", len(bad), bad[:5])
