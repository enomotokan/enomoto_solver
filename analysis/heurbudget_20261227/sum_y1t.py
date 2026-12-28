"""`y` の本計測の集計。python3 sum_y1t.py 結果.jsonl [札1 札2]: (秒+10) の幾何平均の比 (札2÷札1) を並べ替えごと・全体で。
区間は問題 (並べ替えをまとめた塊) の再抽出 10000 回の 95%。時間切れ・異常は制限時間とみなす。"""
import json, math, random, sys
from collections import defaultdict
A, B = (sys.argv[2:4] if len(sys.argv) > 3 else ("y_def", "y_y"))
R = defaultdict(dict)
for l in open(sys.argv[1]):
    r = json.loads(l); R[(r["problem"], r["seed"])][r["tag"]] = r
def sec(r): return min(r["result"].get("time") or r["tl"], r["tl"]) if r["result"].get("status") in ("optimal", "infeasible") else r["tl"]
def ok(r): return r["result"].get("status") in ("optimal", "infeasible")
def rep(name, rows):
    g = defaultdict(list)
    for k, d in rows: g[k[0].split("__")[0]].append(math.log((sec(d[B]) + 10) / (sec(d[A]) + 10)))
    v = list(g.values()); m = lambda x: math.exp(sum(map(sum, x)) / sum(map(len, x)))
    random.seed(1); s = sorted(m(random.choices(v, k=len(v))) for _ in range(10000))
    a = [ok(d[A]) for _, d in rows]; b = [ok(d[B]) for _, d in rows]
    print(f"{name:14s} 組 {len(rows):3d} 比 {m(v):.4f} [{s[250]:.4f}, {s[9750]:.4f}] 解けた {sum(a)} → {sum(b)} (得 {sum(y and not x for x, y in zip(a, b))} 失 {sum(x and not y for x, y in zip(a, b))})")
P = [(k, d) for k, d in sorted(R.items()) if A in d and B in d]
rep("全体", P)
for q, n in (("", "×1"), ("q1", "q1"), ("q2", "q2")): 
    S = [(k, d) for k, d in P if (k[0].split("__") + [""])[1] == q]
    if S: rep(n, S)
C = [(k, d) for k, d in P if d[A]["result"].get("nodes") != d[B]["result"].get("nodes")]
same = [(k, d) for k, d in P if ok(d[A]) and ok(d[B]) and d[A]["result"].get("nodes") == d[B]["result"].get("nodes")]
rep("節点が違う", C); rep("解けて節点同じ", same)
print("問題ごと (3 本の比の幾何平均が 5% 以上動いたもの)")
g = defaultdict(list)
for k, d in P: g[k[0].split("__")[0]].append((k[0], sec(d[A]), sec(d[B])))
for p, v in sorted(g.items(), key=lambda t: sum(math.log((b + 10) / (a + 10)) for _, a, b in t[1])):
    m = math.exp(sum(math.log((b + 10) / (a + 10)) for _, a, b in v) / len(v))
    if abs(m - 1) > .05: print(f"  {p:24s} {m:.3f} ", " / ".join(f"{a:.1f}→{b:.1f}" for _, a, b in v))
