"""1T の LP の手間の当てはめ用のデータ取り: python3 lptick.py <出力の置き場> <python/ の写し> <秒> [同時の本数] [腕 (def,xo)]
LP 240 問 (整数の印を外す) を、二段解法だけ (def) と内点法 + クロスオーバー (xo) で解き、ENOMOTO_DEBUG_LPTICKS・ENOMOTO_DEBUG_IPM の行を <問題>.<腕> に残す。手間の数えは ENOMOTO_MIP_TICKFILL=csdyl。"""
import json, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
R = Path(__file__).resolve().parents[2]; O = Path(sys.argv[1]); O.mkdir(exist_ok=True); TL = sys.argv[3]
REL = 'import sys, highspy\nh = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(sys.argv[1]); a = h.getLp(); a.integrality_ = []; h.passModel(a); h.writeModel(sys.argv[2])'
C = 'import sys, time, enomoto_solver as e\nM = e.Model(); M.readModel(sys.argv[1]); t = time.time(); s = M.solve(threads=1, time_limit=float(sys.argv[2]), lp_solver=sys.argv[3], log=False); print("RES", s.status, round(time.time() - t, 3), s.objective)'
E = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; E.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=sys.argv[2], ENOMOTO_DEBUG_LPTICKS="1", ENOMOTO_DEBUG_IPM="1", ENOMOTO_MIP_TICKFILL="csdyl")
def one(p):
    f = O / f"{p}.mps"
    if (O / f"{p}.xo").exists(): return
    subprocess.run([sys.executable, "-c", REL, str(R / f".miplib_cache/{p}.mps"), str(f)])
    for a, s in [x for x in (("def", "simplex"), ("xo", "ipm_crossover")) if x[0] in (sys.argv + ["def,xo"] * 6)[5]]:
        try: q = subprocess.run([sys.executable, "-c", C, str(f), TL, s], env=E, capture_output=True, text=True, errors="replace", timeout=300); o = q.stderr + q.stdout
        except subprocess.TimeoutExpired as x: o = (x.stderr or b"").decode(errors="replace") + "\nRES timeout"
        (O / f"{p}.{a}").write_text("\n".join(l for l in o.splitlines() if not l.startswith(("IPM t=", "IPM it"))))
    f.unlink()
P = sorted(json.load(open(R / "analysis/rel240g_20261228/problems.json"))["all"], key=lambda p: (R / f".miplib_cache/{p}.mps").stat().st_size)
with ThreadPoolExecutor(int((sys.argv + ["2"])[4])) as ex: list(ex.map(one, P))
