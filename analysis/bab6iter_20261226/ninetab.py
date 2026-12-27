"""腕ごとの根の LP を並べる: python3 ninetab.py nine.jsonl nine_same.txt。反復 = 当方 / HiGHS 種 0・1 の幾何平均。同じ LP になった腕は「=腕」。"""
import collections, json, math, sys
R = {}
for l in open(sys.argv[1]): r = json.loads(l); R[r["lp"], r["arm"]] = r
same = dict(l.split() for l in open(sys.argv[2])); P = list(dict.fromkeys(k.split("@")[0] for k in same)); A = ["def", "signf", "signb", "noproprow", "rdc", "rdcf", "signu", "rdcu", "signm", "rdcm"]
ok = lambda r: r and str(r.get("status")).lower() == "optimal"
def get(k):
    k = same.get(k); o = R.get((k, "d:def")); h = [R.get((k, f"H:s{i}")) for i in (0, 1)]
    return (o["iters"] if ok(o) else None, math.exp(sum(math.log(max(1, r["iters"])) for r in h) / 2) if all(map(ok, h)) else None, next((r["obj"] for r in [o, *h] if ok(r)), None), o.get("secs") if ok(o) else None) if k else None
print("| 問題 | " + " | ".join(A) + " |\n|---|" + "---|" * len(A)); L = collections.defaultdict(list)
for p in P:
    c = []; d = get(p + "@def")
    for a in A:
        k = f"{p}@{a}"; x = get(k)
        if x is None: c.append("LP なし"); continue
        if a != "def" and d:
            for i in (0, 1):
                if x[i] and d[i]: L[a, i].append(math.log(max(1, x[i]) / max(1, d[i])))
        if same[k] != k: c.append("=" + same[k].split("@")[1]); continue
        s = f"{x[0] or '切'} / {'%d' % x[1] if x[1] else '切'}"
        if a == "def" or (d and x[2] is not None and d[2] is not None and abs(x[2] - d[2]) > 1e-6 * max(1, abs(d[2]))): s += f" ({x[2]:.8g})" if x[2] is not None else ""
        c.append(s)
    print(f"| {p} | " + " | ".join(c) + " |")
print("\n既定との比 (幾何平均、当方 / HiGHS):", "、".join(f"{a} {math.exp(sum(L[a,0])/len(L[a,0])):.3f} ({len(L[a,0])}) / {math.exp(sum(L[a,1])/len(L[a,1])):.3f} ({len(L[a,1])})" for a in A[1:]))
