"""写しの測り (`k`・`K`) が本体の道筋を変えないことの確かめ: python gate.py 出力.jsonl 並べる数 腕の列
見た 49 問 (res_v・res_conf の既定・種 1) を、前に 300 秒で進んだ節の 1/4 (解けた問題は 1/4 か 2000 の大きい方) で止め、既定と腕の 節・目的値・下界・LP の反復・強分枝の反復・手間の数え をビットで比べる。
既定は 2 回 (base・base2) 走らせ、既定どうしが違う問題は「既定も揺れる」と分ける (csched008 は混んだ台で既定だけでも揺れる)。
腕が途中で切り替わったら「切替」と出す (一致しなくてよい)"""
import json, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import measure
D = Path(__file__).resolve().parent; out, par, arms = D / sys.argv[1], int(sys.argv[2]), sys.argv[3].split(",")
N = {}
for f in ("res_v.jsonl", "res_conf.jsonl"):
    for r in map(json.loads, open(D / f)):
        if r["arm"] == "base" and r["seed"] == "1": N[r["p"]] = max(r["nodes"] // 4, 2000 if r["status"] == "optimal" else 1)
done = {(r["p"], r["arm"]) for r in map(json.loads, open(out))} if out.exists() else set()
def go(j):
    p, a = j; os_env = dict(ENOMOTO_MIP_NODE_LIMIT=str(N[p]))
    r = measure.one(p, "1", a, 300.0, 1, False, os_env) | dict(lim=N[p])
    with open(out, "a") as f: f.write(json.dumps(r) + "\n")
measure.mark("gate")
with ThreadPoolExecutor(par) as ex: list(ex.map(go, [(p, a) for p in sorted(N) for a in ["base", "base2", *arms] if (p, a) not in done]))
R = {(r["p"], r["arm"]): r for r in map(json.loads, open(out))}; key = lambda r: (r["status"], r["nodes"], r["objective"], r["bound"], str(r["it"]), r["tk"]); cnt = {}
for p in sorted(N):
    for a in arms:
        b, r = R[p, "base"], R[p, a]; q = (r["brrow"] or "").split(); g = lambda k: float(q[q.index(k) + 1]) if k in q else 0
        s = "一致" if key(b) == key(r) else "切替" if g("switched_at") else "時間切れ" if "time_limit" in (b["status"], r["status"], R[p, "base2"]["status"]) else "既定も揺れる" if key(b) != key(R[p, "base2"]) else "★不一致"
        cnt[a, s] = cnt.get((a, s), 0) + 1; print(f"{p:20} {a:8} {s} 節 {b['nodes']} {r['nodes']} 下界 {b['bound']} {r['bound']} 秒 {b['time']:.1f} {r['time']:.1f} 写し {g('shadow_nodes'):.0f} 節 {g('shadow_secs'):.2f} 秒 切替 {g('switched_at'):.0f}")
print(cnt)
