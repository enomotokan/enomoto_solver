"""基底の候補の順 (ENOMOTO_T_XO_LI_ORDER) の比べ: python3 liorder.py <xocount.py の出力> <版の置き場> <作業の置き場> <出力>
5 万行以上 (既定が 3 になる) で押し出しのある LP について、内点法の点を 1 回保存し、そこから順 3・0・2 で仕上げだけを続けて解く (1T、問題ごとに順を回す)"""
import json, os, re, subprocess, sys
from pathlib import Path
R = Path(__file__).resolve().parents[2]; V, W, O = sys.argv[2], Path(sys.argv[3]), Path(sys.argv[4]); W.mkdir(exist_ok=True); O.touch()
REL = 'import sys, highspy\nh = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(sys.argv[1]); a = h.getLp(); a.integrality_ = []; h.passModel(a); h.writeModel(sys.argv[2])'
C = '''
import sys, time, enomoto_solver as e
from enomoto_solver import _core
M = e.Model(); M.readModel(sys.argv[1]); t = time.time(); s = M.solve(threads=1, lp_solver="ipm_crossover", time_limit=400, log=False)
E = dict(_core.last_solve_events()); print("R", s.status, repr(s.objective), round(time.time() - t, 2), round(E.get("simplex_end", 0) - E.get("ipm_end", 0), 2))
'''
def run(f, **k):
    q = subprocess.run([sys.executable, "-c", C, f], env=dict(os.environ, OPENBLAS_NUM_THREADS="1", PYTHONPATH=V, ENOMOTO_DEBUG_CROSSOVER="1", **k), capture_output=True, text=True, errors="replace")
    g = lambda p: (re.search(p, q.stderr) or [None])[0]
    return dict(R=q.stdout.split("R ", 1)[-1].split(), prof=g(r"megiddo prof.*avg_nz=\d+"), piv=g(r"megiddo pivots.*"), sel=g(r"basis selector: .*"), qual=g(r"basis quality: primal_infeas.*"))
K = []
for r in map(json.loads, open(sys.argv[1])):
    L = "\n".join(r.get("L", [])); m = re.search(r"basis from.*\(m=(\d+)\)", L)
    if r["arm"] == "xo" and m and int(m[1]) >= 50000 and "megiddo prof" in L: K.append((r["t"], r["p"]))
done = {json.loads(l)["p"] for l in open(O)}; print(len(K), "問", flush=True)
for n, (_, p) in enumerate(sorted({p: (t, p) for t, p in K}.values())):
    if p in done: continue
    f, pt = str(W / (p + ".mps")), str(W / (p + ".pt")); subprocess.run([sys.executable, "-c", REL, str(R / f".miplib_cache/{p}.mps"), f], check=True, stdout=subprocess.DEVNULL)
    run(f, ENOMOTO_DEBUG_XO_POINT_SAVE=pt); o = dict(p=p); a = ["3", "0", "2"]
    for v in a[n % 3:] + a[:n % 3]: o[v] = run(f, ENOMOTO_DEBUG_XO_POINT_LOAD=pt, ENOMOTO_T_XO_LI_ORDER=v)
    print(p, [(v, o[v]["R"]) for v in a], flush=True); open(O, "a").write(json.dumps(o, ensure_ascii=False) + "\n")
    for x in (f, pt): Path(x).unlink(missing_ok=True)
