"""切のときの道筋の確かめ: python3 same.py 元の版の置き場 秒 問題... (1T・種 1、元の版と今の版で状態・値・下界・ノードを比べる)"""
import json, os, subprocess, sys, concurrent.futures as cf
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]; base, tl, *names = sys.argv[1:]
def one(a):
    n, r = a; e = dict(os.environ, PYTHONPATH=str(Path(r) / "python"), OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED="1")
    q = json.loads(subprocess.run([sys.executable, str(D.parent / "rel240g_20261228/worker.py"), "ours", str(WT / ".miplib_cache" / f"{n}.mps"), tl, "1", "1e-4"], cwd="/", env=e, capture_output=True, text=True).stdout.splitlines()[-1])
    return {k: q[k] for k in ("status", "objective", "bound", "nodes")}, q["time"]
with cf.ThreadPoolExecutor(4) as ex: R = list(ex.map(one, [(n, r) for n in names for r in (base, WT)]))
for i, n in enumerate(names): (a, ta), (b, tb) = R[2 * i], R[2 * i + 1]; print(n, "同じ" if a == b else "違う", a, b if a != b else "", round(ta, 1), round(tb, 1))
