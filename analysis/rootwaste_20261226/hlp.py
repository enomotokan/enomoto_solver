"""HiGHS で LP 緩和 (整数を外す) を 1 スレッドで解き、反復の数と秒を出す。python3 hlp.py 問題 [opt=val ...] → res_hlp.jsonl に 1 行
札の例: presolve=off、dual_simplex_cost_perturbation_multiplier=0、simplex_strategy=1 (双対)"""
import json, sys, time
from pathlib import Path
import highspy
D = Path(__file__).resolve().parent; MAIN = D.parents[1]
p = sys.argv[1]; opts = dict(a.split("=", 1) for a in sys.argv[2:])
h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1)
h.readModel(str(MAIN / ".miplib_cache" / f"{p}.mps"))
lp = h.getLp(); n = lp.num_col_
h.changeColsIntegrality(n, list(range(n)), [highspy.HighsVarType.kContinuous] * n)
for k, v in opts.items():
    v2 = {"on": "on", "off": "off"}.get(v, v)
    try: v2 = int(v2)
    except ValueError:
        try: v2 = float(v2)
        except ValueError: pass
    h.setOptionValue(k, v2)
t0 = time.time(); h.run(); dt = time.time() - t0
info = h.getInfo()
r = {"problem": p, "opts": opts, "status": h.modelStatusToString(h.getModelStatus()), "obj": info.objective_function_value, "iters": info.simplex_iteration_count, "secs": round(dt, 2)}
open(D / "res_hlp.jsonl", "a").write(json.dumps(r) + "\n"); print(json.dumps(r), flush=True)
