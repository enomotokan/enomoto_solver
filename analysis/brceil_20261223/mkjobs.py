"""分枝の値の天井の計測のジョブ表 (2026-12-23、HEAD5 の依頼): python3 mkjobs.py > jobs_brceil_t1.json
候補 3 `ENOMOTO_T_MIP_HY_DYNW_MULT` 0.5・2 と候補 1 `ENOMOTO_T_MIP_DEGEN_MID` 0.7・0.9。既定の腕 (1・0.8) は共用。
問題は、sweep_branch.md の数え (../dynparam_20261223/res_swb_t1.jsonl、P58・1T・120 秒・種 1) から、SWEEP-BRANCH の候補 2・5 と同じ選び方で
候補ごとに 15 問: 判定 50 回以上・半分・2 倍の大きい側の「1 位の列が変わる割合」10% 以上で、数えで 5 秒以上かけて 120 秒までに最適の問題と
120 秒で時間切れの問題。15 問に足りなければ、判定 50 回以上・5 秒以上の残りから変わる割合の高い順に足す。種 1〜3・1T・300 秒。同じ問題・種の全腕を続けて直列に回す (腕の順は種ごとに回す)。"""
import json
R = [json.loads(l) for l in open("../dynparam_20261223/res_swb_t1.jsonl")]
R = [r for r in R if r["dyncount"]]
def top(n, k=15):
    V = []
    for r in R:
        c = r["dyncount"]; j, h, d = (c[f"b_{n}_{x}"] for x in "jhd")
        res = r["result"]
        if j >= 50 and (res["status"] != "optimal" or res["time"] >= 5): V.append((max(h, d) / j, r["problem"]))
    return [p for _, p in sorted(V, reverse=True)[:k]]
S = {"dynw": top("dynw"), "degmid": top("degmid")}
ARMS = {"dynw": [("dynw05", {"ENOMOTO_T_MIP_HY_DYNW_MULT": "0.5"}), ("dynw2", {"ENOMOTO_T_MIP_HY_DYNW_MULT": "2"})],
        "degmid": [("deg07", {"ENOMOTO_T_MIP_DEGEN_MID": "0.7"}), ("deg09", {"ENOMOTO_T_MIP_DEGEN_MID": "0.9"})]}
probs = sorted(set(S["dynw"]) | set(S["degmid"]))
J = []
for seed in (1, 2, 3):
    for p in probs:
        A = [("bc_def", {})] + [a for c in ("dynw", "degmid") if p in S[c] for a in ARMS[c]]
        k = (seed - 1) % len(A)  # 腕の順を種ごとに回す (順の偏りを避ける、SWEEP-BRANCH の jobs_ceil と同じ)
        J += [[p, "ours", seed, 300, t, e] for t, e in A[k:] + A[:k]]
print(json.dumps(J, indent=0))
import sys; print(S, len(probs), len(J), file=sys.stderr)
