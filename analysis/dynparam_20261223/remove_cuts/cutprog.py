"""根のカットを伸びている間だけ続ける試作 ENOMOTO_MIP_CUTPROG=n (analysis/boundgap_20261224/design_cutprog.md) を大きい問題で見る (HEAD5 の依頼 2026-12-25): python3 cutprog.py 作業木 分 [段=s120,s600]
腕 def (既定)・n (CUTPROG=n)・mr8 (CUT_MIN_ROUNDS=8)。4T・直列・種 2・3。段 s120 は 6 問を 120 秒、s600 は uccase9・s250r10 を 600 秒。
札は cp<秒>_<腕>。res_cutprog.jsonl に足す (続きから回る、分を過ぎたら組の切れ目で止まる)。表は ana_cutprog.py。"""
import json, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; WT = sys.argv[1]; T1 = time.time() + 60 * float(sys.argv[2]); ST = (sys.argv[3] if len(sys.argv) > 3 else "s120,s600").split(",")
A = [("def", {}), ("n", {"ENOMOTO_MIP_CUTPROG": "n"}), ("mr8", {"ENOMOTO_T_MIP_CUT_MIN_ROUNDS": "8"})]
J = {"s120": ("uccase9 s250r10 map16715-04 co-100 uccase12 app1-2".split(), 120), "s600": (["uccase9", "s250r10"], 600)}
O = D / "res_cutprog.jsonl"; left = 0
for i, (st, s, p) in enumerate((st, s, p) for st in ST for s in (2, 3) for p in J[st][0]):
    tl = J[st][1]; done = {(r["problem"], r["seed"], r["tag"]) for r in map(json.loads, open(O))} if O.exists() else set(); r = i % 3
    g = [[p, "ours", s, tl, f"cp{tl}_{a}", dict(e, THREADS="4")] for a, e in A[r:] + A[:r] if (p, s, f"cp{tl}_{a}") not in done]
    if not g: continue
    if time.time() + len(g) * tl > T1: left += len(g); continue
    f = D / "jobs_cp_now.json"; f.write_text(json.dumps(g)); subprocess.run([sys.executable, str(D.parent / "run_dc.py"), str(f), str(O), WT], check=True); f.unlink()
print("残り", left, flush=True)
