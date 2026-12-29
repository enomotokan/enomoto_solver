"""Netlib を auto・1T で、ENOMOTO_LP_ALT1T が切 (off)・入 (on を 2 回)・入で内点法の見込みを 1/100 にしたもの (early を 2 回) で解き、HiGHS と比べる: python3 netlib_alt.py <mps の置き場> (4 本同時、秒は目安)
決定性は、2 回の解 (x のハッシュ)・両側の手間・番の切り替えの数が同じかで見る。"""
import glob, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
C = 'import sys, time, hashlib, enomoto_solver as e\nM = e.Model(); M.readModel(sys.argv[1]); t = time.time(); s = M.solve(threads=1, time_limit=300, log=False); t = time.time() - t\ntry: x = hashlib.md5(repr([v.value for v in (M.variables() if callable(M.variables) else M.variables)]).encode()).hexdigest()[:8]\nexcept Exception as q: x = type(q).__name__\nprint("RESULT", s.status, repr(s.objective), x, round(t, 2))'
H = 'import sys, highspy\nh = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(sys.argv[1]); h.run(); print("RESULT", h.modelStatusToString(h.getModelStatus()).lower(), h.getObjectiveValue())'
def run(c, f, **e):
    q = subprocess.run([sys.executable, "-c", c, f], env=dict(os.environ, OPENBLAS_NUM_THREADS="1", ENOMOTO_DEBUG_RACE="1", **e), capture_output=True, text=True, errors="replace")
    A = re.findall(r"two-phase (\w+), ipm (\w+(?:\(\w+\))?), work ipm (\S+) two-phase (\S+), (\d+) switches", q.stderr)
    return q.stdout[q.stdout.rfind("RESULT"):].split()[1:] or [q.stderr[-200:]], A
E = dict(ENOMOTO_T_LP_ALT_ITERS="0.33")
def one(f): return [os.path.basename(f), run(C, f), run(C, f, ENOMOTO_LP_ALT1T="1"), run(C, f, ENOMOTO_LP_ALT1T="1"), run(C, f, ENOMOTO_LP_ALT1T="1", **E), run(C, f, ENOMOTO_LP_ALT1T="1", **E), run(H, f)[0]]
ok = lambda a, h: a[:1] == h[:1] and (a[0] != "optimal" or abs(float(a[1]) - float(h[1])) <= 1e-6 * (1 + abs(float(h[1]))))
with ThreadPoolExecutor(4) as ex: R = list(ex.map(one, sorted(glob.glob(sys.argv[1] + "/*.mps"))))
print(len(R), "問 一致", {k: sum(ok(r[i][0], r[6]) for r in R) for i, k in ((1, "off"), (2, "on"), (4, "early"))}, "切り替わった", {k: sum(bool(r[i][1]) for r in R) for i, k in ((2, "on"), (4, "early"))}, "内点法側の勝ち", {k: sum(any(a[0] == "NotSolved" for a in r[i][1]) for r in R) for i, k in ((2, "on"), (4, "early"))})
same = lambda a, b: a[0][:3] == b[0][:3] and a[1] == b[1]
for r in R:
    if not same(r[2], r[3]) or not same(r[4], r[5]): print("2 回で違う", r[0], r[2:6])
    if not all(ok(r[i][0], r[6]) for i in (1, 2, 4)): print("食い違い", r)
