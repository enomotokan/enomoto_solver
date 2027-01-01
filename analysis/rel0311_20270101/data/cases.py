"""tests/data/lp_bugs の回帰例を 1 版で解く。PYTHONPATH=<版の写し> python3 cases.py <スレッド> <出力> [回数] [名前…]
正しい値は src/simplex/lpcheck.rs の試験の表 (("名前", 値)) から。行ごとに 名前・状態・値・秒・厳しい方の破れ (行は 1+|右辺| との比)。"""
import sys, re, time, glob, os, json, math, subprocess
from pathlib import Path
R = Path(__file__).resolve().parents[3]; D = R / "tests/data/lp_bugs"
ONE = r'''
import sys, json, time, math, enomoto_solver as e
L = open(sys.argv[1]).read().splitlines(); n, m = map(int, L[0].split()[:2]); M = e.Model(); V = []; B = []
for l in L[1:n+1]:
    q = l.split(); a, b, c = map(float, q[:3]); V.append(M.add_variable(int if q[3:] == ["i"] else float, a, b)); B.append((c, q[3:] == ["i"]))
RR = []; M.set_objective(sum(c * x for x, (c, _) in zip(V, B)))
for l in L[n+1:n+1+m]:
    q = l.split(); a, b = float(q[0]), float(q[1]); r = [(int(q[k]), float(q[k+1])) for k in range(3, len(q), 2)]; RR.append((a, b, r))
    x = sum(v * V[j] for j, v in r) if r else 0 * V[0]
    if a == b: M.add_constraint(x == b)
    else:
        if b < math.inf: M.add_constraint(x <= b)
        if a > -math.inf: M.add_constraint(x >= a)
t = time.time(); mip = any(i for _, i in B); s = M.solve(threads=int(sys.argv[2]), time_limit=float(sys.argv[3]), log=False, **(dict(mip_rel_gap=0.0) if mip else dict(lp_solver=sys.argv[4]))); t = time.time() - t
v = 0
if s.status == "optimal":
    X = [z.value for z in V]
    for a, b, r in RR:
        y = math.fsum(c * X[j] for j, c in r); v = max(v, (a - y) / (1 + abs(a)) if a > -math.inf else 0, (y - b) / (1 + abs(b)) if b < math.inf else 0)
print("RES", json.dumps([s.status, s.objective, round(t, 2), v]))
'''
if __name__ == "__main__":
    T, out, K = sys.argv[1], sys.argv[2], int((sys.argv[3:4] or ["1"])[0]); N = sys.argv[4:] or sorted(p.stem for p in D.glob("*.txt"))
    src = (R / "src/simplex/lpcheck.rs").read_text(); W = {}
    for a, b in re.findall(r'\("(\w+)",\s*(-?[\d._]+(?:e-?\d+)?)\)', src): W.setdefault(a, float(b.replace("_", "")))
    for p in N:
        for k in range(K):
            try: q = subprocess.run([sys.executable, "-c", ONE, str(D / f"{p}.txt"), T, "20", os.environ.get("CASES_LP", "simplex")], capture_output=True, text=True, timeout=60); z = [l for l in q.stdout.splitlines() if l.startswith("RES")]; r = json.loads(z[0][4:]) if z else ["crash", q.stderr[-200:], 0, 0]
            except subprocess.TimeoutExpired: r = ["hang", None, 60, 0]
            open(out, "a").write(json.dumps(dict(p=p, t=T, want=W.get(p), r=r)) + "\n")
