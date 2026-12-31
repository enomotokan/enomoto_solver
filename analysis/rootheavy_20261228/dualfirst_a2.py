"""案 (B) の手直しの線 (a) の測り直し: python3 dualfirst_a2.py <版の置き場> <LP の置き場> <出力> <回数> 問題…
診断を一切付けない (dualfirst_a.py の ENOMOTO_DEBUG_EXT_ITERS は道筋を変えていた)。1T、内点法から全部、札の切・入を交互に。
仕上げの秒 = simplex_end - ipm_end。状態・目的値・壁時計も残し、最適でない走りがあれば印を付ける"""
import json, math, os, subprocess, sys
V, L, O, N, P = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), sys.argv[5:]
C = '''
import sys, time, json, enomoto_solver as e
from enomoto_solver import _core
M = e.Model(); M.readModel(sys.argv[1]); t = time.time(); s = M.solve(threads=1, lp_solver="ipm_crossover", time_limit=900, log=False); w = time.time() - t
E = dict(_core.last_solve_events()); print("R" + json.dumps(dict(st=s.status, obj=s.objective, wall=w, fin=E["simplex_end"] - E.get("ipm_end", 0), df=E.get("xo_dual_first", 0))))
'''
def run(p, v):
    env = {k: x for k, x in os.environ.items() if not k.startswith("ENOMOTO")}
    q = subprocess.run([sys.executable, "-c", C, f"{L}/{p}.mps"], env=dict(env, OPENBLAS_NUM_THREADS="1", PYTHONPATH=V, ENOMOTO_XO_DUALFIRST=v), capture_output=True, text=True, errors="replace")
    return dict(p=p, v=v, **json.loads(q.stdout.split("R", 1)[1]))
F = open(O, "a"); G = []
for p in P:
    T = {"0": [], "1": []}
    for i in range(N):
        for v in ("01", "10")[i % 2]: r = run(p, v); F.write(json.dumps(r) + "\n"); F.flush(); T[v].append(r)
    a, b = (sum(r["fin"] for r in T[v]) / N for v in "01"); G.append(math.log(b / a)); A = T["0"] + T["1"]
    bad = [(r["v"], r["st"]) for r in A if r["st"] != "optimal"]; ob = [r["obj"] for r in A if r["obj"] is not None]
    print("==", p, {v: [round(r["fin"], 2) for r in T[v]] for v in "01"}, "比 %.3f" % (b / a), "道に入った" if any(r["df"] for r in T["1"]) else "入らない", "目的値の幅 %.1e" % ((max(ob) - min(ob)) / max(1, abs(ob[0]))), "最適でない: %s" % bad if bad else "", flush=True)
print("幾何平均 %.3f" % math.exp(sum(G) / len(G)))
