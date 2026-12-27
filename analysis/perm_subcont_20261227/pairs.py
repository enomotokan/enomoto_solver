"""同じ台で交互に回した 2 腕を対で比べる: python3 pairs.py <res.jsonl> <札A (基準)> <札B>。
比は (秒+10) の幾何平均 (時間切れは上限の秒) を ×1・q1・q2 と合わせて。95% は問題を 10000 回引き直した bootstrap (同じ問題の並べ替え・種は一緒に引く)。
道筋 (状態・ノード・LP の反復・目的・下界) が違った走りと、目的値の食い違いも出す。"""
import json, math, random, sys
R = {}
for r in map(json.loads, open(sys.argv[1])): R[r["tag"], r["problem"], r["seed"]] = r
A, B = sys.argv[2:4]
ok = lambda r: r["result"]["status"].lower() == "optimal"
sec = lambda r: r["result"]["time"] if ok(r) else r["tl"]
def ratio(ks):
    g = {}
    for p, s in ks: g.setdefault(p.split("__")[0], []).append(math.log((sec(R[B, p, s]) + 10) / (sec(R[A, p, s]) + 10)))
    n = sum(map(len, g.values())); q = sorted(g); rnd = random.Random(1); bs = []
    for _ in range(10000):
        x = [v for _ in q for v in g[q[rnd.randrange(len(q))]]]; bs.append(math.exp(sum(x) / len(x)))
    bs.sort(); return f"{math.exp(sum(v for x in g.values() for v in x) / n):.4f} [{bs[249]:.4f}, {bs[9749]:.4f}] n={n}"
K = sorted((p, s) for t, p, s in R if t == A and (B, p, s) in R)
suf = lambda p: p.split("__")[1] if "__" in p else "×1"
for v in dict.fromkeys(["×1"] + sorted(suf(p) for p, _ in K)):
    k = [x for x in K if suf(x[0]) == v]
    if k: print(v, ratio(k), "解けた", sum(ok(R[(A,) + x]) for x in k), "→", sum(ok(R[(B,) + x]) for x in k))
print("合わせて", ratio(K))
path = lambda r: tuple(r["result"].get(c) for c in ("status", "nodes", "iterations", "lp_iterations", "objective", "bound"))
d = [x for x in K if path(R[(A,) + x]) != path(R[(B,) + x])]
print("両方解けて道筋が同じ", sum(ok(R[(A,) + x]) and x not in d for x in K), "本。違うもの (時間切れは打ち切りの時点の差も含む):")
for x in d:
    a, b = R[(A,) + x]["result"], R[(B,) + x]["result"]
    if ok(R[(A,) + x]) or ok(R[(B,) + x]) or a["objective"] != b["objective"]:
        print("  ", x, a["status"], round(a["time"], 2), a["nodes"], a["objective"], "→", b["status"], round(b["time"], 2), b["nodes"], b["objective"])
bad = [x for x in K if ok(R[(A,) + x]) and ok(R[(B,) + x]) and abs(R[(A,) + x]["result"]["objective"] - R[(B,) + x]["result"]["objective"]) > 1e-6 * max(1, abs(R[(A,) + x]["result"]["objective"]))]
print("目的値の食い違い", bad)
