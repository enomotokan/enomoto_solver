"""段 1 の問題選び (計測の前に決めた決まり)。reorder_20261227 の既定の結果 (並べ替えの種 1・2 = q1・q2) だけを使う。
敏感 20 問: ×1 が 30 秒以内に解けた問題のうち、q1・q2 の (秒+10) の比の幾何平均の大きい順。
対照 5 問: ×1 が 2 秒以上 30 秒以内のうち、q1・q2 の |log 比| の大きい方が小さい順。
作業表: 並べ替えの種 11 はソルバーの種 1、種 12 はソルバーの種 2 と組にし、×1 も両方の種で流す (×1 の種 1 が当たりだった偏りを除く)。
同じ (問題, 種) の 6 つの腕は続けて流し、順は問題ごとに回す。"""
import json, math
from collections import defaultdict
R = defaultdict(dict)
for f, t in (("res_ro_t1.jsonl", "ro_def"), ("res_ow3_t1.jsonl", "ow3_def")):
    for r in map(json.loads, open("../reorder_20261227/" + f)):
        if r["tag"] == t:
            p, _, v = r["problem"].partition("__"); q = r["result"]; ok = q["status"].lower() == "optimal"
            R[p][v or "x1"] = (q["time"] if ok else 60, ok)
S = []
for p, d in R.items():
    if not d["x1"][1] or d["x1"][0] > 30: continue
    e = [math.log((d[v][0] + 10) / (d["x1"][0] + 10)) for v in ("q1", "q2")]; S.append((sum(e) / 2, max(map(abs, e)), p, d["x1"][0]))
sens = [x[2] for x in sorted(S, reverse=True)[:20]]
ctl = [x[2] for x in sorted(S, key=lambda x: x[1]) if x[3] >= 2 and x[2] not in sens][:5]
json.dump({"sens": sens, "ctl": ctl}, open("problems1.json", "w"), indent=0)
J = []
for os_, ss in ((11, 1), (12, 2)):
    for i, p in enumerate(sens + ctl):
        A = ["", *(f"__{k}{os_}" for k in "abcde")]; k = (i + (os_ == 12) * 3) % 6
        J += [[p + v, ss, 60, "ok1", {"THREADS": 1}] for v in A[k:] + A[:k]]
json.dump(J, open("jobs_s1_t1.json", "w"))
print(len(J), sens, ctl)
