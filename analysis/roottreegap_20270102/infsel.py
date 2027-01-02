"""P58 と 240 問から、上下限が無限の整数列・費用つきの連続列がある問題を選ぶ: python3 infsel.py → infsel.jsonl (元の問題での数)。MPS は .miplib_cache に取る。"""
import json, sys
import highspy, numpy as np
from common import *
sys.path.insert(0, str(MAIN / "scripts")); from run_miplib_benchmark import fetch
def names(o): return {o} if isinstance(o, str) else set().union(set(), *map(names, o.values() if isinstance(o, dict) else o)) if isinstance(o, (dict, list)) else set()
A = {"P58": {x[0] for s in json.load(open(MAIN / "analysis/scipslow_20261119/shards_P.json"))["shards"] for x in s}, "240": names(json.load(open(MAIN / "analysis/rel240g_20261228/problems.json")))}
O = D / "infsel.jsonl"; done = {json.loads(l)["problem"] for l in open(O)} if O.exists() else set()
for p in sorted(set().union(*A.values()) | set(B + C)):
    if p in done: continue
    try: f = fetch(p, MAIN / ".miplib_cache")
    except Exception as e: print(p, "取れない", e, flush=True); continue
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(str(f)); lp = h.getLp(); n = lp.num_col_
    I = np.array([int(t) for t in lp.integrality_]) == 1 if len(lp.integrality_) else np.zeros(n, bool); c = np.array(lp.col_cost_); w = (np.array(lp.col_lower_) < -1e20) | (np.array(lp.col_upper_) > 1e20)
    r = dict(problem=p, sets=[k for k in A if p in A[k]], nint=int(I.sum()), infint=int((w & I).sum()), ncont=int((~I).sum()), infcont=int((w & ~I).sum()), infcost=int((w & ~I & (c != 0)).sum()), nobj=int((c != 0).sum())); open(O, "a").write(json.dumps(r) + "\n")
