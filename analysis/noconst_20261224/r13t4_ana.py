"""13 個の形 (newt4) と 20 個だけ (x20t4) の P58 4T の秒の比: python3 r13t4_ana.py res_r13_t4_s1.jsonl res_r13_t4_s2.jsonl。
比は (秒 + 10) の相乗平均、時間切れは上限の秒。区間は問題で引き直す bootstrap 95%。「道筋 1」= 状態・ノード数・目的値が同じ組を 1 と数えた全体の比。"""
import collections, json, math, random, sys
R = {}
for f in sys.argv[1:]:
    for r in map(json.loads, open(f)): R[r["problem"], r["seed"], r["tag"]] = dict(r["result"], tl=r["tl"])
E = []; C = collections.defaultdict(lambda: [0, 0, 0]); bad = []
for p, s in sorted({k[:2] for k in R}):
    if (p, s, "x20t4") not in R or (p, s, "newt4") not in R: print("片側だけ", p, s); continue
    a, b = R[p, s, "x20t4"], R[p, s, "newt4"]; c = C[s]; c[0] += 1; c[1] += a["status"] == "optimal"; c[2] += b["status"] == "optimal"
    t = [min(x["time"], x["tl"]) if x["status"] == "optimal" else x["tl"] for x in (a, b)]
    if a["status"] != b["status"]: print("状態が違う", p, s, a["status"], b["status"], a["time"], b["time"])
    if a["status"] == b["status"] == "optimal" and abs(a["objective"] - b["objective"]) > 1e-6 * max(1, abs(a["objective"])): bad.append((p, s, a["objective"], b["objective"]))
    same = (a["status"], a["nodes"], a["objective"]) == (b["status"], b["nodes"], b["objective"])
    E.append((p, s, math.log((t[1] + 10) / (t[0] + 10)), same, t, a["status"] == "optimal" or b["status"] == "optimal"))
    if a["status"] == b["status"] == "time_limit": print("時間切れ %s 種 %d 終わりの値 %s → %s 下界 %s → %s" % (p, s, a["objective"], b["objective"], a.get("best_bound", a.get("bound")), b.get("best_bound", b.get("bound"))))
def ci(E):
    D = collections.defaultdict(list); [D[e[0]].append(e[2]) for e in E]; P = list(D); q = random.Random(1)
    f = lambda S: math.exp(sum(d for p in S for d in D[p]) / sum(len(D[p]) for p in S)); b = sorted(f(q.choices(P, k=len(P))) for _ in range(4000))
    return "%.3f [%.3f, %.3f] (%d 組)" % (f(P), b[100], b[3899], len(E))
X = ("mc11", "timtab1", "noswot"); print("目的値の違い", bad or "なし")
for n, e in [("種 %d" % s, [x for x in E if x[1] == s]) for s in sorted(C)] + [("合計", E)]:
    print(n, ci(e), "| 道筋 1", ci([(p, s, 0. if q else d) for p, s, d, q, *_ in e]), "| 3 問を除く", ci([x for x in e if x[0] not in X]), "| physiciansched6-2 を除く", ci([x for x in e if x[0] != "physiciansched6-2"]))
print("解けた数", {s: c for s, c in C.items()}, "同じ道筋の組", sum(e[3] for e in E), "その比", ci([e for e in E if e[3]]))
for p, s, d, q, t, _ in sorted(E, key=lambda e: -e[2]):
    if abs(d) > math.log(1.2): print("  %s 種 %d %.2f 倍 (%.1f → %.1f 秒)" % (p, s, math.exp(d), *t))
