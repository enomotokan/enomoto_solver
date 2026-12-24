"""道筋の変わる束 (../remove_cuts.md 3 節) の計測: python3 run_b.py 作業木 分 種,種,... [スレッド=1]
腕 def・b1・b2 を P58 で、同じ (問題, 種) の全腕を続けて直列に ../run_dc.py で走らせ、res_b.jsonl に足す (続きから回る、決めた分を過ぎたら組の切れ目で止まる)。1T・300 秒。"""
import json, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; WT = sys.argv[1]; T1 = time.time() + 60 * float(sys.argv[2]); SEEDS = [int(s) for s in sys.argv[3].split(",")]; TH = sys.argv[4] if len(sys.argv) > 4 else "1"
T = "ENOMOTO_T_MIP_"; H = "1000000000"
B1 = {T + "PATH_STARTS": H, T + "NODE_FC_PATH_STARTS": H, T + "MCF_MAX_AGGS": H, T + "ROOT_CUT_HIGHS_MAX_CUTS": H, T + "NODE_CUT_ADAPT_DENSITY": "0", "ENOMOTO_T_FC_ROW_FRAC": "0.5",
      T + "CLIQUE_MAX": H, T + "PATH_AGG_MAX_ROW_LEN": H, T + "NODECNT_ROOT_PATH": "1", T + "NODE_TAB_ROWS": H, T + "NODE_MAX_CUTS": H, T + "CUT_MIN_ROUNDS": "0"}
B2 = {"ENOMOTO_MIP_NODE_CUT_MAXLEN": "0", "ENOMOTO_T_CMIRDELTA_NK": H, T + "CMIR_NDELTA": H, T + "MPSEP_GATE_R": "0", T + "MPSEP_STALL_EPS": "0", T + "CUT_CLIQUE_EXTEND_MIN_FRAC": "0",
      T + "D2B_AGE": H, T + "ROOT_MAX_CUTS": H}
ARMS = [("def", {}), ("b1", B1), ("b2", B2)]; OUT = D / "res_b.jsonl"; sfx = "" if TH == "1" else "_t" + TH
P = list(dict.fromkeys(j[0] for j in json.load(open(D.parent / "jobs_dc2.json"))))
done = {(r["tag"], r["problem"], r["seed"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set(); left = 0
for s in SEEDS:
    for i, p in enumerate(P):
        r = (i + s) % 3; g = [[p, "ours", s, 300, f"rmb_{a}{sfx}", dict(e, **({} if TH == "1" else {"THREADS": TH}))] for a, e in ARMS[r:] + ARMS[:r]]
        g = [j for j in g if (j[4], p, s) not in done]
        if not g: continue
        if time.time() > T1: left += len(g); continue
        J = D / "jobs_b_now.json"; J.write_text(json.dumps(g)); subprocess.run([sys.executable, str(D.parent / "run_dc.py"), str(J), str(OUT), WT], check=True); J.unlink()
print("残り", left, flush=True)
