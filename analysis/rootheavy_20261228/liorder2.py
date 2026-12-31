"""案 (A) の確かめ: python3 liorder2.py <fin|auto4> <版の置き場> <作業の置き場> <出力> <秒の上限> <LP の mps>…
fin   = 1T。内点法の点を 1 回保存し、そこから既定・順 0 の仕上げだけを続けて解く。auto4 = 4T の自動で全体を解く。問題ごとに順を入れ替える"""
import json, os, re, subprocess, sys
from pathlib import Path
MODE, V, W, O, TL = sys.argv[1], sys.argv[2], Path(sys.argv[3]), Path(sys.argv[4]), float(sys.argv[5]); W.mkdir(exist_ok=True); O.touch()
C = f'''
import sys, time, enomoto_solver as e
from enomoto_solver import _core
M = e.Model(); M.readModel(sys.argv[1]); t = time.time(); s = M.solve(threads={4 if MODE == "auto4" else 1}, {"" if MODE == "auto4" else 'lp_solver="ipm_crossover", '}time_limit={TL}, log=False)
E = dict(_core.last_solve_events()); print("R", s.status, repr(s.objective), round(time.time() - t, 2), round(E.get("simplex_end", 0) - E.get("ipm_end", 0), 2) if "ipm_end" in E else None)
'''
def run(f, arm, **k):
    env = dict(os.environ, OPENBLAS_NUM_THREADS="1", PYTHONPATH=V, ENOMOTO_DEBUG_CROSSOVER="1", **k)
    if arm == "0": env["ENOMOTO_T_XO_LI_ORDER"] = "0"
    try: q = subprocess.run([sys.executable, "-c", C, f], env=env, capture_output=True, text=True, errors="replace", timeout=TL * 1.5 + 300)
    except subprocess.TimeoutExpired: return dict(R=["hang", None, TL * 1.5 + 300, None])
    g = lambda p: (re.search(p, q.stderr) or [None])[0]
    return dict(R=q.stdout.split("R ", 1)[-1].split() or [f"rc{q.returncode}"], prof=g(r"megiddo prof.*avg_nz=\d+"), piv=g(r"megiddo pivots.*"), sel=g(r"basis selector: .*"), basis=g(r"basis from.*"), probe=g(r"probe: .*"), qual=g(r"basis quality: primal_infeas.*"))
done = {json.loads(l)["p"] for l in open(O)}
for n, f in enumerate(sys.argv[6:]):
    p = Path(f).stem
    if p in done: continue
    o = dict(p=p, mode=MODE); k = dict(ENOMOTO_DEBUG_XO_PROBE="100")
    if MODE == "fin":
        pt = str(W / (p + ".pt")); r = run(f, "def", ENOMOTO_DEBUG_XO_POINT_SAVE=pt); o["first"] = r
        if not os.path.exists(pt): print(p, "点なし", r["R"], flush=True); open(O, "a").write(json.dumps(o) + "\n"); continue
        k = dict(ENOMOTO_DEBUG_XO_POINT_LOAD=pt, ENOMOTO_DEBUG_XO_PROBE="100")
    for a in (("def", "0"), ("0", "def"))[n % 2]: o[a] = run(f, a, **k)
    print(p, o["def"]["R"], o["0"]["R"], flush=True); open(O, "a").write(json.dumps(o, ensure_ascii=False) + "\n")
    if MODE == "fin": os.unlink(pt)
