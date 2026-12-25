"""b2d (MPSEP_GATE_R・NODE_CUT_MAXLEN をなくす) の害の確かめ、b1 の 10 個入りの最新の版で: python3 harm.py 作業木 分 [段=harm,p58,tle] [腕=hm_def,hm_b2d]
段 harm: 1T の timtab1・eil33-2 と 4T の neos5 を種 5〜12。段 p58: 1T・種 5 の P58 (tle は前の計測で両方が時間切れだった 10 問、p58 は残りの 48 問)。
段 more: 種 5 だけ遅かった rout・qiu・pk1 の 1T を種 6〜8。段 split: 同じ 3 問を種 9〜16 (腕 hm_def,hm_b2d,hm_gate,hm_maxlen で 1 個ずつに分ける)。段 p58b・p58t4: 48 問の 1T 種 6・4T 種 5。
300 秒・直列、同じ (問題, 種) の腕を続けて走らせ、順は種ごとに入れ替える。res_harm.jsonl に足す (続きから回る、分を過ぎたら組の切れ目で止まる)。"""
import json, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; WT = sys.argv[1]; T1 = time.time() + 60 * float(sys.argv[2]); ST = (sys.argv[3] if len(sys.argv) > 3 else "harm,p58,tle").split(",")
G = {"ENOMOTO_T_MIP_MPSEP_GATE_R": "0"}; M = {"ENOMOTO_MIP_NODE_CUT_MAXLEN": "0"}; ALL = {"hm_def": {}, "hm_b2d": {**G, **M}, "hm_gate": G, "hm_maxlen": M}
A = (sys.argv[4] if len(sys.argv) > 4 else "hm_def,hm_b2d").split(",")
TLE = "assign1-5-8 blp-ar98 bppc4-08 cvs16r128-89 gen-ip002 gen-ip054 mas74 neos-1456979 ran14x18-disj-8 supportcase26".split()
P = list(dict.fromkeys(j[0] for j in json.load(open(D.parent / "jobs_dc2.json"))))
J = {"harm": [(p, s, t) for s in range(5, 13) for p, t in (("timtab1", 1), ("eil33-2", 1), ("neos5", 4))], "p58": [(p, 5, 1) for p in P if p not in TLE], "tle": [(p, 5, 1) for p in TLE],
     "more": [(p, s, 1) for s in (6, 7, 8) for p in ("rout", "qiu", "pk1")],
     "p58b": [(p, 6, 1) for p in P if p not in TLE], "p58t4": [(p, 5, 4) for p in P if p not in TLE],
     "split": [(p, s, 1) for s in range(9, 17) for p in ("rout", "qiu", "pk1")]}
O = D / "res_harm.jsonl"; left = 0
for i, (p, s, t) in enumerate(j for st in ST for j in J[st]):
    done = {(r["problem"], r["seed"], r["tag"]) for r in map(json.loads, open(O))} if O.exists() else set()
    r = (i + s) % len(A); sfx = "" if t == 1 else f"_t{t}"
    g = [[p, "ours", s, 300, a + sfx, dict(ALL[a], **({} if t == 1 else {"THREADS": str(t)}))] for a in A[r:] + A[:r] if (p, s, a + sfx) not in done]
    if not g: continue
    if time.time() > T1: left += len(g); continue
    f = D / "jobs_hm_now.json"; f.write_text(json.dumps(g)); subprocess.run([sys.executable, str(D.parent / "run_dc.py"), str(f), str(O), WT], check=True); f.unlink()
print("残り", left, flush=True)
