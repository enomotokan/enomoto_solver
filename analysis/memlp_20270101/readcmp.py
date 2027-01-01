"""MPS の読み込みが前の版と同じか: python3 readcmp.py <版の PYTHONPATH> <問題…> → 1 行ずつ、変数・目的・名前のハッシュと制約・非零の数 (行の中身は ENOMOTO の PRESOLVE_HASH で前処理ごと比べる: ab.py の pre)と秒・最大 RSS。2 つの版で出して diff する (秒と RSS は標準エラー)。"""
import gzip, hashlib, os, sys
if len(sys.argv) > 2 and sys.argv[1] != "1":
    import subprocess
    from concurrent.futures import ThreadPoolExecutor
    V = sys.argv[1]
    def go(f): return subprocess.run([sys.executable, __file__, "1", f], env=dict(os.environ, PYTHONPATH=V), capture_output=True, text=True)
    with ThreadPoolExecutor(3) as ex:
        for r in ex.map(go, sys.argv[2:]): print(r.stdout, end="", flush=True); print(r.stderr[-300:], end="", file=sys.stderr)
    sys.exit()
import pickle, resource, time
from enomoto_solver import _core
f = sys.argv[2]; t0 = time.time(); m = _core.PyModel(); op = gzip.open if f.endswith(".gz") else open
try:
    if hasattr(m, "read_mps_file"):
        with op(f, "rb") as fh: r = m.read_mps_file(lambda: (fh.seek(0), fh)[1])
    else:
        with op(f, "rt", encoding="latin-1") as fh: r = m.read_mps(fh.read())
except ValueError as e: print(os.path.basename(f), "ValueError", e); sys.exit()
t = time.time() - t0; rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss >> 10
h = hashlib.md5()
for x in (r[0], list(r[1]), r[2], m.variable_bounds(), m.objective_terms()): h.update(repr(x).encode())
print(os.path.basename(f), m.n_variables(), m.n_constraints(), m.n_nonzeros(), h.hexdigest()); print(os.path.basename(f), round(t, 2), "秒", rss, "MB", file=sys.stderr)
