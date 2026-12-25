"""道筋の変わる束 (../remove_cuts.md 3 節) の計測: python3 run_b.py 作業木 分 種,種,... [スレッド=1] [腕,腕,...=def,b1,b2] [問題,...=P58]
腕 def・b1・b2 を P58 で、同じ (問題, 種) の全腕を続けて直列に ../run_dc.py で走らせ、res_b.jsonl に足す (続きから回る、決めた分を過ぎたら組の切れ目で止まる)。1T・300 秒。
腕 def2・def3 は既定のもう 1 回 (台の揺れの物差し)、b2n は b2 から D2B_AGE を抜いた形、b1r は b1 から PATH_AGG_MAX_ROW_LEN を抜いた形、b2x・b2y は b2 を半分に割った形、x_* は b2x・b2c の 1 個ずつ (x_mxeps だけは 2 個)、def4・b2c は既定と、b2 から遅さの元 (KEEP) を戻した 5 個の形。"""
import json, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; WT = sys.argv[1]; T1 = time.time() + 60 * float(sys.argv[2]); SEEDS = [int(s) for s in sys.argv[3].split(",")]; TH = sys.argv[4] if len(sys.argv) > 4 else "1"
T = "ENOMOTO_T_MIP_"; H = "1000000000"
B1 = {T + "PATH_STARTS": H, T + "NODE_FC_PATH_STARTS": H, T + "MCF_MAX_AGGS": H, T + "ROOT_CUT_HIGHS_MAX_CUTS": H, T + "NODE_CUT_ADAPT_DENSITY": "0", "ENOMOTO_T_FC_ROW_FRAC": "0.5",
      T + "CLIQUE_MAX": H, T + "PATH_AGG_MAX_ROW_LEN": H, T + "NODECNT_ROOT_PATH": "1", T + "NODE_TAB_ROWS": H, T + "NODE_MAX_CUTS": H, T + "CUT_MIN_ROUNDS": "0"}
B2 = {"ENOMOTO_MIP_NODE_CUT_MAXLEN": "0", "ENOMOTO_T_CMIRDELTA_NK": H, T + "CMIR_NDELTA": H, T + "MPSEP_GATE_R": "0", T + "MPSEP_STALL_EPS": "0", T + "CUT_CLIQUE_EXTEND_MIN_FRAC": "0",
      T + "D2B_AGE": H, T + "ROOT_MAX_CUTS": H}
X = {"ENOMOTO_MIP_NODE_CUT_MAXLEN", T + "MPSEP_STALL_EPS", T + "CUT_CLIQUE_EXTEND_MIN_FRAC", T + "ROOT_MAX_CUTS"}  # b2 の半分 (b2x)。残りの 4 つ (CMIR の倍率 2 つ・MPSEP_GATE_R・D2B_AGE) が b2y
ALL = {"def": {}, "b1": B1, "b2": B2, "def2": {}, "def3": {}, "b2n": {k: v for k, v in B2.items() if k != T + "D2B_AGE"},
       "b1r": {k: v for k, v in B1.items() if k != T + "PATH_AGG_MAX_ROW_LEN"}, "b2x": {k: v for k, v in B2.items() if k in X}, "b2y": {k: v for k, v in B2.items() if k not in X}}
ALL.update({"x_" + n: {k: B2[k]} for n, k in (("maxlen", "ENOMOTO_MIP_NODE_CUT_MAXLEN"), ("eps", T + "MPSEP_STALL_EPS"), ("clq", T + "CUT_CLIQUE_EXTEND_MIN_FRAC"), ("rootmax", T + "ROOT_MAX_CUTS"))})
KEEP = {T + "D2B_AGE", T + "ROOT_MAX_CUTS", T + "CUT_CLIQUE_EXTEND_MIN_FRAC"}; ALL.update(def4={}, b2c={k: v for k, v in B2.items() if k not in KEEP})
ALL.update({"x_" + n: {k: B2[k]} for n, k in (("nk", "ENOMOTO_T_CMIRDELTA_NK"), ("nd", T + "CMIR_NDELTA"), ("gate", T + "MPSEP_GATE_R"))}); ALL["x_mxeps"] = {**ALL["x_maxlen"], **ALL["x_eps"]}
ALL.update(def5={}, b2d={**ALL["x_gate"], **ALL["x_maxlen"]}, b2e={**ALL["x_gate"], **ALL["x_maxlen"], **ALL["x_nk"]})  # 分けた後に残った 2 個・3 個の束
if len(sys.argv) > 6 and sys.argv[6] == "solved": TLE = "assign1-5-8 blp-ar98 bppc4-08 cvs16r128-89 gen-ip002 gen-ip054 mas74 neos-1456979 ran14x18-disj-8 supportcase26".split()  # def4・b2c の両方が 300 秒で時間切れの 10 問を除く
ARMS = [(a, ALL[a]) for a in (sys.argv[5] if len(sys.argv) > 5 else "def,b1,b2").split(",")]; OUT = D / "res_b.jsonl"; sfx = "" if TH == "1" else "_t" + TH
P = list(dict.fromkeys(j[0] for j in json.load(open(D.parent / "jobs_dc2.json"))))
if len(sys.argv) > 6: P = [p for p in P if p not in TLE] if sys.argv[6] == "solved" else sys.argv[6].split(",")
done = {(r["tag"], r["problem"], r["seed"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set(); left = 0
for s in SEEDS:
    for i, p in enumerate(P):
        r = (i + s) % len(ARMS); g = [[p, "ours", s, 300, f"rmb_{a}{sfx}", dict(e, **({} if TH == "1" else {"THREADS": TH}))] for a, e in ARMS[r:] + ARMS[:r]]
        g = [j for j in g if (j[4], p, s) not in done]
        if not g: continue
        if time.time() > T1: left += len(g); continue
        J = D / "jobs_b_now.json"; J.write_text(json.dumps(g)); subprocess.run([sys.executable, str(D.parent / "run_dc.py"), str(J), str(OUT), WT], check=True); J.unlink()
print("残り", left, flush=True)
