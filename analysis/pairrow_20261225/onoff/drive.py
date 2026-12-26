"""PAIRROW の切 (off)・入 (in)・ecn を直列に回す: python3 drive.py <区切りの分> [4t|1t] (片方のスレッド数だけ。台を分けるときに使う)。run_ab.py を 1 本ずつ呼び、続きから回る。
区切りの時刻を過ぎたら次の 1 本を始めない (走りの途中では切らない)。600 秒。順 (HEAD5 の希望):
 段 1: 解けた実績のある 10 問の 4T 種 4〜6 → 段 2: 同じ問題の 1T 種 4 → 段 3: 残りの 12 問の 4T 種 4 → 段 4: 1T の残り (種 5・6 と、残りの問題)、4T の残りの問題の種 5・6
省くもの: 種 4 でどの腕も時間切れの問題の種 5・6 (同じスレッド数)。4T 種 4 で切・入とも時間切れの問題の 1T。
ecn は前処理が入と違う問題だけ (precount.jsonl)。swath3 は別のセッションが測るので除く。腕の順は問題と種でずらす"""
import json, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent; W = "/home/user/es_onoff"; end = time.time() + 60 * float(sys.argv[1]); only = int(sys.argv[2][0]) if len(sys.argv) > 2 else None
ENV = {"off": "0", "in": "1", "ecn": "ecn"}; OUT = {t: D.parent / f"res_onoff_t{t}.jsonl" for t in (4, 1)}
pc = {(r["threads"], r["p"], r["arm"]): r for r in map(json.loads, open(D / "precount.jsonl"))}
SOLV = "nh97_tension neos-2987310-joes swath2 neos-1396125 mc7 mc8 neos-4724674-aorere neos-4260495-otere ci-s4 neos-3209519-ruhr".split()
REST = [p for p in (D.parent / "ecn23/problems.txt").read_text().split() if p != "swath3" and p not in SOLV]
arms = lambda t, p: ["off", "in"] + (["ecn"] if any(pc[t, p, "in"][k] != pc[t, p, "ecn"][k] for k in ("dump", "log")) else [])
def done(): return {(t, r["problem"], r["seed"], r["tag"][:-1]): r["result"].get("status") for t in OUT if OUT[t].exists() for r in map(json.loads, open(OUT[t]))}
PLAN = [(1, 4, s, SOLV) for s in (4, 5, 6)] + [(2, 1, 4, SOLV), (3, 4, 4, REST)] + [(4, 1, s, SOLV) for s in (5, 6)] + [(4, 4, s, REST) for s in (5, 6)] + [(4, 1, s, REST) for s in (4, 5, 6)]
for stage, t, s, PR in PLAN:
    if only and t != only: continue
    for i, p in enumerate(PR):
        A = arms(t, p); k = (i + s) % len(A); A = A[k:] + A[:k]; d = done(); to = lambda th, x: all(d.get((th, p, 4, a)) == "time_limit" for a in x)
        if t == 1 and PR is REST and not all((4, p, 4, a) in d for a in ("off", "in")): print("4T の種 4 がまだ:", p); continue
        if (s > 4 and to(t, A)) or (t == 1 and to(4, ("off", "in"))): continue
        for a in A:
            if (t, p, s, a) in d: continue
            if time.time() > end: print("区切り 段", stage, t, p, s, a); sys.exit(0)
            with tempfile.NamedTemporaryFile("w", suffix=".json") as f:
                json.dump([[p, "ours", s, 600, f"{a}{t}", {"ENOMOTO_MIP_PAIRROW": ENV[a], "THREADS": t}]], f); f.flush()
                subprocess.run([sys.executable, str(D.parent / "run_ab.py"), f.name, str(OUT[t]), W], check=True)
print("回せるものは全部終わり")
