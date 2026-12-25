"""大きい問題で上限なしの害を探す (HEAD5 の依頼 2026-12-25、app1-2 が根の経路集約で時間を使い切ったのを受けて): python3 big.py 作業木 分 [腕,腕]
4T・120 秒・種 1・直列。どの腕も ENOMOTO_T_MIP_PATH_STARTS=1000。new = 今の既定 (RMCUT の残り 9 個入り)、old = ENOMOTO_MIP_RMCUT=0、b2d = new + MPSEP_GATE_R・NODE_CUT_MAXLEN をなくす。
res_big.jsonl に足す (続きから回る、分を過ぎたら組の切れ目で止まる)。腕 cmr8 (CUT_MIN_ROUNDS 8) を入れると 3 問・種 2〜4。表は ana_big.py。"""
import json, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; WT = sys.argv[1]; T1 = time.time() + 60 * float(sys.argv[2]); A = (sys.argv[3] if len(sys.argv) > 3 else "new,old,b2d").split(",")
B = {"ENOMOTO_T_MIP_PATH_STARTS": "1000", "THREADS": "4"}
ALL = {"new": B, "old": {**B, "ENOMOTO_MIP_RMCUT": "0"}, "b2d": {**B, "ENOMOTO_T_MIP_MPSEP_GATE_R": "0", "ENOMOTO_MIP_NODE_CUT_MAXLEN": "0"}, "cmr8": {**B, "ENOMOTO_T_MIP_CUT_MIN_ROUNDS": "8"}}
# gfd-schedulen11 は手元になく取れない (名前が引けない)。代わりに lectsched-5-obj・savsched1 を足した
P = "app1-2 supportcase10 physiciansched6-2 uccase9 map16715-04 lectsched-5-obj s250r10 savsched1 neos-3402454-bohle square47".split(); SEEDS = [1]
if "cmr8" in A: P, SEEDS = ["uccase9", "s250r10", "map16715-04"], [2, 3, 4]  # CUT_MIN_ROUNDS (前の値 8) をなくした影響か
O = D / "res_big.jsonl"; left = 0
for i, (s, p) in enumerate((s, p) for s in SEEDS for p in P):
    done = {(r["problem"], r["seed"], r["tag"]) for r in map(json.loads, open(O))} if O.exists() else set(); r = i % len(A)
    g = [[p, "ours", s, 120, "big_" + a, ALL[a]] for a in A[r:] + A[:r] if (p, s, "big_" + a) not in done]
    if not g: continue
    if time.time() > T1: left += len(g); continue
    f = D / "jobs_big_now.json"; f.write_text(json.dumps(g)); subprocess.run([sys.executable, str(D.parent / "run_dc.py"), str(f), str(O), WT], check=True); f.unlink()
print("残り", left, flush=True)
