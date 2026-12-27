"""段 1 の足した組 (HEAD5 の注意を受けて、段 1 の結果を集計する前に決めた)。×1 の結果は一切見ず、混ぜた種どうし (q1 と q2) の
(秒+10) の |log 比| の大きい順に 20 問 (「散らばり組」)。どちらも時間切れの問題は 0 になるので入らない。
すでに段 1 の作業表にある問題は流し直さず、無い問題だけを同じ形 (種 11・12、6 腕) の作業表にする。"""
import json, math
from collections import defaultdict
R = defaultdict(dict)
for f, t in (("res_ro_t1.jsonl", "ro_def"), ("res_ow3_t1.jsonl", "ow3_def")):
    for r in map(json.loads, open("../reorder_20261227/" + f)):
        if r["tag"] == t:
            p, _, v = r["problem"].partition("__"); q = r["result"]
            R[p][v or "x1"] = q["time"] if q["status"].lower() == "optimal" else 60
S = sorted(((abs(math.log((d["q1"] + 10) / (d["q2"] + 10))), p) for p, d in R.items()), reverse=True)[:20]
P = json.load(open("problems1.json")); old = P["sens"] + P["ctl"]
P["scat"] = [p for _, p in S]; new = [p for p in P["scat"] if p not in old]
json.dump(P, open("problems1.json", "w"), indent=0)
J = []
for os_, ss in ((11, 1), (12, 2)):
    for i, p in enumerate(new):
        A = ["", *(f"__{k}{os_}" for k in "abcde")]; k = (i + (os_ == 12) * 3) % 6
        J += [[p + v, ss, 60, "ok1", {"THREADS": 1}] for v in A[k:] + A[:k]]
json.dump(J, open("jobs_s1b_t1.json", "w"))
print("散らばり組", [(p, round(math.exp(x), 2)) for x, p in S]); print("足す", len(new), new, len(J))
