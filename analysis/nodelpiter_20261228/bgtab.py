"""サブ MIP でも gz を使う試し (bgsub) と既定 (old) の P58 1T: python3 bgtab.py"""
import json, math
R = {}
for l in open("res_bgsub_1t.jsonl"):
    r = json.loads(l); R.setdefault(r["problem"], {})[r["tag"]] = r
L = []; same = 0; hs = {"old": 0, "bgsub": 0}; mh = 0; tot = 0; T = lambda x: min(x["result"]["time"], 60) if x["result"]["status"] == "optimal" else 60
for p, d in R.items():
    a, b = d["old"], d["bgsub"]; k = lambda x: (x["result"]["status"], x["result"]["objective"], x["result"]["nodes"]); L.append(math.log((T(b) + 1) / (T(a) + 1)))
    for t in hs: hs[t] += d[t]["nl"].get("sub heavy", [0, 0, 0])[2]
    mh += a["nl"].get("main heavy", [0, 0, 0])[2]; tot += T(a)
    s = [x["nl"].get("sub heavy", [0, 0, 0]) for x in (a, b)]
    if k(a) == k(b) and a["result"]["status"] == "optimal": same += 1
    if s[0][2] > .3 or s[1][2] > .3 or k(a)[0] != k(b)[0] or (a["result"]["status"] == "optimal" and k(a) != k(b)): print(p, k(a), k(b), f"{T(a):.1f}->{T(b):.1f} サブの重い LP 前 {s[0]} 後 {s[1]}")
n = len(L); m = sum(L) / n; sd = (sum((x - m) ** 2 for x in L) / (n - 1)) ** .5
print(f"組 {n} 解けて同じ道筋 {same} 解けた数", [sum(d[t]["result"]["status"] == "optimal" for d in R.values()) for t in ("old", "bgsub")], f"比 {math.exp(m):.3f} [{math.exp(m-1.96*sd/n**.5):.3f}, {math.exp(m+1.96*sd/n**.5):.3f}]", "重い LP の秒の計: サブ", hs, f"本体 {mh:.1f} 全部の走の秒 {tot:.0f}")
