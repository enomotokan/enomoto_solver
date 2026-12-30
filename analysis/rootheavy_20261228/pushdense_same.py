"""押し出しの密な回し方 (ENOMOTO_XO_PUSH_DENSE、既定 1) が =0 と同じ道筋かの確かめ: python3 pushdense_same.py <netlib の mps> <xocount.py の出力> <置き場>
netlib 全部と、xocount で押し出しがあり 40 秒以内に終わった LP を、ipm_crossover (1T) で解き、状態・目的値・解・節目の数 (入れ替え・境界へ・残り)・LP の手間を比べる。密な回し方が働いた数も出す"""
import glob, json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
R = Path(__file__).resolve().parents[2]; W = Path(sys.argv[3]); W.mkdir(exist_ok=True)
REL = 'import sys, highspy\nh = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(sys.argv[1]); a = h.getLp(); a.integrality_ = []; h.passModel(a); h.writeModel(sys.argv[2])'
C = '''
import sys, hashlib, enomoto_solver as e
from enomoto_solver import _core
M = e.Model(); M.readModel(sys.argv[1]); s = M.solve(threads=1, lp_solver="ipm_crossover", time_limit=900, log=False)
try: x = hashlib.md5(repr([v.value for v in (M.variables() if callable(M.variables) else M.variables)]).encode()).hexdigest()
except Exception: x = "-"
print("R", s.status, repr(s.objective), x, *[(k, v) for k, v in _core.last_solve_events() if k in ("xo_leftover", "xo_megiddo_pivots", "xo_megiddo_bound", "xo_megiddo_unresolved", "xo_dual_megiddo_pushed")])
'''
def run(f, v):
    q = subprocess.run([sys.executable, "-c", C, f], env=dict(os.environ, OPENBLAS_NUM_THREADS="1", ENOMOTO_DEBUG_CROSSOVER="1", ENOMOTO_XO_PUSH_DENSE=v), capture_output=True, text=True, errors="replace")
    z = [(m[1], m[2]) for m in re.finditer(r"megiddo prof.*?(\d+)x, .*avg_nz=(\d+)", q.stderr)]; return q.stdout.split("R ", 1)[-1].strip(), z
def one(j):
    kind, f = j; g = f
    if kind == "m": g = str(W / (Path(f).stem + ".mps")); subprocess.run([sys.executable, "-c", REL, f, g], check=True, stdout=subprocess.DEVNULL)
    a, b = run(g, "0"), run(g, "1")
    if kind == "m": os.unlink(g)
    return Path(f).stem, a, b
N = [("n", f) for f in sorted(glob.glob(sys.argv[1] + "/*.mps"))]; K = [r for r in map(json.loads, open(sys.argv[2])) if r["arm"] == "xo" and r["st"] == "optimal" and r["t"] < 40 and any("megiddo prof" in l for l in r["L"])]
bad = push = dense = 0
with ThreadPoolExecutor(3) as ex:
    for p, a, b in ex.map(one, N + [("m", str(R / f".miplib_cache/{r['p']}.mps")) for r in K]):
        push += bool(b[1]); dense += a[1] != b[1]
        if a[0] != b[0] or not a[0] or [z[0] for z in a[1]] != [z[0] for z in b[1]]: bad += 1; print("違う", p, a, b)
print("netlib", len(N), "MIPLIB の LP", len(K), "押し出しあり", push, "密な回し方が働いた", dense, "違い", bad); sys.exit(bad > 0)
