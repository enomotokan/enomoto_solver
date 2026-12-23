"""今夜の既定 4 つ (PLSB を外す・Ewwj、RHDIVE の s・GZRx、RR2FIX の WS・GcYE、IBYLD fnhc・Eug) を戻した形と先端の既定の前後比べの作業表を作る (HEAD5 の依頼、2026-12-23、GU3W。today4_20261223/gen.py の写し)。
python3 gen.py
- 腕: pre = 4 つを全部戻す環境変数 (下の PRE、各担当の記録で確かめる)、post = 先端の既定。同じ版の .so で環境変数だけ変える。
- P58 × 種 1・2 × 300 秒。1T は ../dynparam_20261223/run_dc.py、4T は run_dc_t4.py で回す (作業表は [問題, "ours", 種, 秒, 札, {環境変数}])。
- 問題で 2 つに分ける (台 A・B)。分け方は res_dc_FVQq.jsonl (P58 1T 種 1・300 秒) の秒で、和が近くなるように大きい順に詰める。
- 同じ (問題, 種) の pre・post は続けて回す。"""
import json
from pathlib import Path
D = Path(__file__).resolve().parent
PRE = json.load(open(D / "pre_env.json"))
T = {}
for l in open(D.parent / "dynparam_20261223/res_dc_FVQq.jsonl"):
    r = json.loads(l)
    if r["seed"] == 1 and r["problem"] not in T:
        x = r["result"]; T[r["problem"]] = x.get("time") if x.get("status") == "optimal" else 300.0
assert len(T) == 58, len(T)
sh = {"A": [], "B": []}; tot = {"A": 0.0, "B": 0.0}
for p in sorted(T, key=lambda p: -T[p]):
    k = min(tot, key=tot.get); sh[k].append(p); tot[k] += T[p]
for k in sh:
    for th, pre in (("t1", "n4"), ("t4", "n4t4")):
        J = []
        for s in (1, 2):
            for p in sh[k]:
                J.append([p, "ours", s, 300, f"{pre}_pre", PRE]); J.append([p, "ours", s, 300, f"{pre}_post", {}])
        json.dump(J, open(D / f"jobs_{th}_{k}.json", "w"))
    print(k, len(sh[k]), "問", f"種 1 の 1T の秒の和 {tot[k]:.0f}", sh[k])
