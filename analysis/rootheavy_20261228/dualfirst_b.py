"""案 (B) の線 (b)・(c): python3 dualfirst_b.py <fin|auto4> <版> <点の置き場> <出力> <秒の上限> <LP の mps>…
fin = 1T。内点法の点を 1 回保存し、そこから札 ENOMOTO_XO_DUALFIRST の切・入の仕上げだけを続けて解く。auto4 = 4T の自動で全体を解く。
問題ごとに順を入れ替える。道に入ったかは節目 xo_dual_first (双対に押し出す本数) で見る。診断は付けない (点の保存・読み込みだけ)。続きから回る"""
import json, os, subprocess, sys
from pathlib import Path
MODE, V, W, O, TL = sys.argv[1], sys.argv[2], Path(sys.argv[3]), Path(sys.argv[4]), float(sys.argv[5]); W.mkdir(exist_ok=True); O.touch()
C = f'''
import sys, time, json, enomoto_solver as e
from enomoto_solver import _core
M = e.Model(); M.readModel(sys.argv[1]); t = time.time(); s = M.solve(threads={4 if MODE == "auto4" else 1}, {"" if MODE == "auto4" else 'lp_solver="ipm_crossover", '}time_limit={TL}, log=False); w = time.time() - t
E = dict(_core.last_solve_events()); print("R" + json.dumps(dict(st=s.status, obj=s.objective, wall=round(w, 3), fin=round(E["simplex_end"] - E["ipm_end"], 3) if "ipm_end" in E and "simplex_end" in E else None, df=E.get("xo_dual_first"))))
'''
B = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO")} | dict(OPENBLAS_NUM_THREADS="1", PYTHONPATH=V)
def run(f, arm, **k):
    try: q = subprocess.run([sys.executable, "-c", C, f], env=dict(B, ENOMOTO_XO_DUALFIRST=arm, **k), capture_output=True, text=True, errors="replace", timeout=TL * 1.5 + 300)
    except subprocess.TimeoutExpired: return dict(st="hang", wall=TL * 1.5 + 300)
    return json.loads(q.stdout.split("R", 1)[1]) if "R{" in q.stdout else dict(st=f"rc{q.returncode}", err=q.stderr[-200:])
done = {json.loads(l)["p"] for l in open(O)}
for n, f in enumerate(sys.argv[6:]):
    p = Path(f).stem
    if p in done: continue
    o = dict(p=p, mode=MODE); k = {}
    if MODE == "fin":
        pt = W / (p + ".pt"); o["first"] = run(f, "0", ENOMOTO_DEBUG_XO_POINT_SAVE=str(pt)); k = dict(ENOMOTO_DEBUG_XO_POINT_LOAD=str(pt))
    if MODE != "fin" or pt.exists():
        for a in (("0", "1"), ("1", "0"))[n % 2]: o[a] = run(f, a, **k)
        if MODE == "fin": pt.unlink()
    open(O, "a").write(json.dumps(o) + "\n"); print(p, *(f"{a}: {o[a]['st']} {o[a].get('fin')} {o[a]['wall']} df={o[a].get('df')}" for a in "01" if a in o), "" if "0" in o else f"点なし {o['first']['st']}", flush=True)
