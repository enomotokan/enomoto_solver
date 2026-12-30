"""内点法 + 仕上げの段ごとの秒と数を、当方と HiGHS (IPX) で取る: python3 xocount.py <出力.jsonl> <python/ の写し> <置き場> <秒> <枠の秒> <腕 (xo,ipx)> 問題…
MIP の整数の指定を外した LP、1T、直列。問題ごとに腕の順を回す。xo = lp_solver="ipm_crossover"。L に CROSSOVER の行、ev に節目の時刻、HiGHS は記録の行をそのまま残す"""
import json, os, re, subprocess, sys, time
from pathlib import Path
R = Path(__file__).resolve().parents[2]; out, PY, W, TL, BX, AR = sys.argv[1], sys.argv[2], Path(sys.argv[3]), sys.argv[4], float(sys.argv[5]), sys.argv[6].split(","); W.mkdir(exist_ok=True); END = time.time() + BX
REL = 'import sys, highspy\nh = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(sys.argv[1]); a = h.getLp(); a.integrality_ = []; h.passModel(a); h.writeModel(sys.argv[2])'
XO = 'import sys, time, json, enomoto_solver as e\nfrom enomoto_solver import _core\nM = e.Model(); M.readModel(sys.argv[1]); t = time.time(); s = M.solve(threads=1, time_limit=float(sys.argv[2]), lp_solver="ipm_crossover", log=False); t = time.time() - t\nprint("RES " + json.dumps(dict(st=s.status, obj=s.objective, t=round(t, 3), ev=[(k, round(v, 4)) for k, v in _core.last_solve_events()])))'
HI = 'import sys, time, json, highspy\nh = highspy.Highs(); [h.setOptionValue(*o) for o in (("threads", 1), ("time_limit", float(sys.argv[2])), ("solver", "ipx"), ("run_crossover", "on"), ("log_dev_level", 1))]; h.readModel(sys.argv[1]); t = time.time(); h.run(); t = time.time() - t; i = h.getInfo()\nprint("\\nRES " + json.dumps(dict(st=h.modelStatusToString(h.getModelStatus()), obj=i.objective_function_value, t=round(t, 3), it=[i.simplex_iteration_count, i.ipm_iteration_count, i.crossover_iteration_count])))'
B = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; B["OPENBLAS_NUM_THREADS"] = "1"; SRC = (Path(PY) / "HEAD").read_text().strip()
done = {(r["p"], r["arm"]) for r in map(json.loads, open(out))} if Path(out).exists() else set()
for i, p in enumerate(sys.argv[7:]):
    k = i % len(AR); arms = [a for a in AR[k:] + AR[:k] if (p, a) not in done]
    if not arms: continue
    if time.time() > END: print("枠の終わり", p, i); break
    f = W / f"{p}.mps"; f.exists() or subprocess.run([sys.executable, "-c", REL, str(R / f".miplib_cache/{p}.mps"), str(f)], check=True, stdout=subprocess.DEVNULL)
    for a in arms:
        c, e = ([sys.executable, "-c", XO, str(f), TL], dict(B, PYTHONPATH=PY, ENOMOTO_DEBUG_CROSSOVER="1")) if a == "xo" else ([sys.executable, "-c", HI, str(f), TL], B)
        try: q = subprocess.run(c, env=e, capture_output=True, text=True, errors="replace", timeout=float(TL) * 1.5 + 120); o = q.stdout; er = q.stderr
        except subprocess.TimeoutExpired: o, er = "", ""
        r = dict(p=p, arm=a, src=SRC if a == "xo" else "highspy 1.16.1"); m = re.search(r"^RES (.*)$", o, re.M); r.update(json.loads(m[1]) if m else dict(st="fail"))
        r["L"] = [l[:400] for l in er.splitlines() if l.startswith("CROSSOVER")][:60] if a == "xo" else [l.strip()[:160] for l in o.splitlines() if re.search(r"rossover|push|ipx|IPX|Runtime|pivots|Presolve|reduced to|rows,", l)][:60]
        open(out, "a").write(json.dumps(r) + "\n"); print(p, a, r["st"], r.get("t"), flush=True)
    f.unlink()
