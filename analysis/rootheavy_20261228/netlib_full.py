"""Netlib を ipm_crossover の明示で、押し出しの上限なし (full) と前の動き (cur) で解き、HiGHS と比べる: python3 netlib_full.py <mps の置き場> <スレッド数> (4 本同時、秒は目安)"""
import glob, json, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
C = 'import sys, time, enomoto_solver as e\nM = e.Model(); M.readModel(sys.argv[1]); t = time.time(); s = M.solve(threads=int(sys.argv[2]), time_limit=300, lp_solver="ipm_crossover", log=True); print("\\nRESULT", s.status, repr(s.objective), round(time.time() - t, 2))'
H = 'import sys, highspy\nh = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(sys.argv[1]); h.run(); print("RESULT", h.modelStatusToString(h.getModelStatus()).lower(), h.getObjectiveValue())'
def run(c, f, **e):
    q = subprocess.run([sys.executable, "-c", c, f, sys.argv[2]], env=dict(os.environ, OPENBLAS_NUM_THREADS="1", **e), capture_output=True, text=True, errors="replace")
    return q.stdout[q.stdout.rfind("RESULT"):].split()[1:], [x.split("crossover: ")[1].split(";")[0] for x in q.stdout.splitlines() if "method instead" in x]
def one(f): return os.path.basename(f), run(C, f), run(C, f, ENOMOTO_XO_EXPLICIT_FULL="0"), run(H, f)[0]
ok = lambda a, h: a[:1] == h[:1] and (a[0] != "optimal" or abs(float(a[1]) - float(h[1])) <= 1e-6 * (1 + abs(float(h[1]))))
with ThreadPoolExecutor(4) as ex: R = list(ex.map(one, sorted(glob.glob(sys.argv[1] + "/*.mps"))))
print(len(R), "問 一致 full", sum(ok(r[1][0], r[3]) for r in R), "cur", sum(ok(r[2][0], r[3]) for r in R), "目的値が同じ", sum(r[1][0][1] == r[2][0][1] for r in R))
for r in R:
    if r[1][1] or r[2][1] or not ok(r[1][0], r[3]) or abs(float(r[1][0][2]) - float(r[2][0][2])) > 0.5: print(r)
