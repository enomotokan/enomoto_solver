"""ENOMOTO_LP_ALT1T の既定化で変わってはいけない道筋の確かめ: python3 altdef_same.py <netlib の mps の置き場> <MIP の mps の置き場>
札の =0 と既定で、(1) 1T の simplex・ipm_crossover の指定は解のハッシュと節目の名の並びが同じ、(2) MIP (1T、ノード上限 20) は目的値・ノード・LP の反復・解が同じ、
(3) どれも交互 (ALT1T の行) に入らない。4T の auto は同時実行で勝ち手が時刻によるので、(3) と目的値だけを見る。見込みは 1/100 にして、入るなら必ず入る設定にする"""
import glob, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
C = '''
import sys, hashlib, enomoto_solver as e
M = e.Model(); M.readModel(sys.argv[1]); k = dict(node_limit=20) if sys.argv[4] == "mip" else {}
s = M.solve(threads=int(sys.argv[2]), lp_solver=None if sys.argv[3] == "-" else sys.argv[3], time_limit=600, log=False, **k)
try: x = hashlib.md5(repr([v.value for v in (M.variables() if callable(M.variables) else M.variables)]).encode()).hexdigest()[:10]
except Exception: x = "-"
ev = [a for a, _ in e._core.last_solve_events()] if sys.argv[4] == "lp" else []
print("R", s.status, repr(s.objective), x, s.nodes, getattr(s, "lp_iterations", None), hashlib.md5(repr(ev).encode()).hexdigest()[:8])
'''
def run(f, th, sv, kind, v):
    E = {k: w for k, w in os.environ.items() if k != "ENOMOTO_LP_ALT1T"}; E.update(OPENBLAS_NUM_THREADS="1", ENOMOTO_DEBUG_RACE="1", ENOMOTO_T_LP_ALT_ITERS="0.48", **({"ENOMOTO_LP_ALT1T": "0"} if v == 0 else {}))
    q = subprocess.run([sys.executable, "-c", C, f, str(th), sv, kind], env=E, capture_output=True, text=True, errors="replace"); return q.stdout.split("R ")[-1].split(), "ALT1T:" in q.stderr
P = ["p0201", "air05", "mzzv42z", "neos8", "exp-1-500-5-5", "qnet1", "mik-250-20-75-4", "30n20b8", "timtab1", "bnatt400", "sp97ar", "swath1", "fastxgemm-n2r6s0t2", "neos-1456979", "seymour1", "gen-ip054"]
P = [sys.argv[2] + f"/{p}.mps" for p in P if os.path.exists(sys.argv[2] + f"/{p}.mps")]; L = sorted(glob.glob(sys.argv[1] + "/*.mps"))
J = [(f, 1, sv, "lp") for f in L for sv in ("simplex", "ipm_crossover")] + [(f, 4, "-", "lp") for f in L[::4]] + [(f, 1, "-", "mip") for f in P]
def one(j): return j, run(*j, 0), run(*j, 1)
bad = 0; n = {}
with ThreadPoolExecutor(3) as ex:
    for j, a, b in ex.map(one, J):
        k = (j[1], j[2], j[3]); n[k] = n.get(k, 0) + 1
        same = (a[0][0] == b[0][0] and (a[0][1] == b[0][1] or abs(float(a[0][1]) - float(b[0][1])) <= 1e-6 * max(1, abs(float(a[0][1]))))) if j[1] == 4 else a[0] == b[0]
        if not same or a[1] or b[1] or not a[0]: bad += 1; print("違う", j, a, b)
print("組", n, "違い", bad)
