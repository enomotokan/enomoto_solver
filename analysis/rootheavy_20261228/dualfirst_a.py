"""案 (B) の線 (a): python3 dualfirst_a.py <版の置き場> <LP の置き場> <出力> <回数> 問題…
内点法から全部を 1T で解き、仕上げの秒 (ipm_end から simplex_end) を札の切・入で交互に比べる。相補の残差・押し出しの本数・仕上げの反復も残す"""
import json, math, os, re, subprocess, sys
V, L, O, N, P = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), sys.argv[5:]
C = '''
import sys, enomoto_solver as e
from enomoto_solver import _core
M = e.Model(); M.readModel(sys.argv[1]); s = M.solve(threads=1, lp_solver="ipm_crossover", time_limit=900, log=False)
E = dict(_core.last_solve_events()); print("R", s.status, repr(s.objective), round(E["simplex_end"] - E.get("ipm_end", 0), 2), round(E.get("megiddo_end", 0) - E.get("ipm_end", 0), 2), round(E.get("dual_first_end", 0), 2))
'''
def run(p, v):
    q = subprocess.run([sys.executable, "-c", C, f"{L}/{p}.mps"], env=dict(os.environ, OPENBLAS_NUM_THREADS="1", PYTHONPATH=V, ENOMOTO_DEBUG_CROSSOVER="1", ENOMOTO_DEBUG_EXT_ITERS="1", ENOMOTO_XO_DUALFIRST=v), capture_output=True, text=True, errors="replace")
    return dict(p=p, v=v, R=q.stdout.split("R ", 1)[-1].split() or [str(q.returncode)], L=[l[:260] for l in q.stderr.splitlines() if re.search(r"dual first|repair:|quality: primal_inf|cleanup status|iterations|iters|vertex obj|dual megiddo|ipm status", l)][:30], err=q.stderr[-300:] if q.returncode else "")
F = open(O, "a"); G = []
for p in P:
    T = {"0": [], "1": []}
    for i in range(N):
        for v in ("01", "10")[i % 2]:
            r = run(p, v); F.write(json.dumps(r, ensure_ascii=False) + "\n"); F.flush(); T[v].append(float(r["R"][2]) if len(r["R"]) > 2 else math.inf); o = r["R"]
            if i == 0: print(p, v, r["R"], r["err"]); [print("    ", l[10:]) for l in r["L"] if v == "1" or "quality" in l or "iter" in l]
    a, b = (sum(T[v]) / N for v in "01"); G.append(math.log(b / a)); print("==", p, T, "比 %.3f" % (b / a), flush=True)
print("幾何平均 %.3f" % math.exp(sum(G) / len(G)))
