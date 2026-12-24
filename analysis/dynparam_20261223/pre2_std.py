"""標準の数え方: (秒 + 10) の比の幾何平均、時間切れ・落ちは制限の秒として 58 問全部を入れる。python3 pre2_std.py res.jsonl 既定の札 束の札 [種,種] [--same] [--x=除く問題]
--same: 組が結果に無い問題は、並列の走で道筋が同じだったので比 1 と数える (1T の種 1・2)"""
import json, math, statistics as st, sys
a = [x for x in sys.argv[1:] if x != "--same"]; same = "--same" in sys.argv; A, B = a[1:3]; NO = {x[4:] for x in a[3:] if x.startswith("--x=")}; a = [x for x in a if not x.startswith("--x=")]
S = [int(x) for x in a[3].split(",")] if len(a) > 3 else None
P = sorted({j[0] for j in json.load(open("jobs_pre2E4T.json"))} - NO)
R = {(r["tag"], r["problem"], r["seed"]): r for r in map(json.loads, (l for f in a[0].split("+") for l in open(f)))}
def t(r): q = r["result"]; return min(q["time"], r["tl"]) if q["status"] == "optimal" else r["tl"]
def g(l, k=10):
    m = sum(l) / len(l); e = st.stdev(l) / len(l) ** .5 if len(l) > 1 else 0
    return f"{math.exp(m):.4f} [{math.exp(m - 1.96 * e):.3f}, {math.exp(m + 1.96 * e):.3f}] ({len(l)})"
al, o1, so = [], [], [0, 0]
for s in S or sorted({k[2] for k in R if k[0] == A}):
    l, n = [], 0
    for p in P:
        x, y = R.get((A, p, s)), R.get((B, p, s))
        if not (x and y):
            if same: l.append(0.0); o1.append(0.0); so[0] += 1; so[1] += 1
            else: n += 1
            continue
        l.append(math.log((t(y) + 10) / (t(x) + 10))); ok = [r["result"]["status"] == "optimal" for r in (x, y)]; so[0] += ok[0]; so[1] += ok[1]
        if all(ok): o1.append(math.log((y["result"]["time"] + 1) / (x["result"]["time"] + 1)))
    print("種", s, "(秒+10) 全部", g(l), f"未計測 {n}" if n else ""); al += l
print("合わせて (秒+10)", g(al), " 参考: 両方最適 (秒+1)", g(o1), " 最適の数 既定・束", so)
