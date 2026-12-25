"""15 個の効きの内訳 (20 個あり = x35 / x20): python3 x22_sub.py 結果.jsonl…。手間 (TICKS の total) の比。両腕とも解けた組だけ。区間は問題で引き直す bootstrap 95%。"""
import collections, gzip, json, math, random, re, sys
L = "../removeC_20261224/logs/"; R = {}
for f in sys.argv[1:]:
    for r in map(json.loads, open(f)): R[r["tag"], r["problem"], r["seed"]] = r["result"]
def tk(t, p, s):
    m = re.findall(r"^MIP: TICKS cpu \S+ total (\d+)", gzip.open(f"{L}{t}_{p}_s{s}.log.gz", "rt").read(), re.M); return int(m[-1]) if m else 0
E = []; st = collections.defaultdict(collections.Counter)
for (t, p, s), b in sorted(R.items()):
    if t != "x35" or ("x20", p, s) not in R: continue
    a = R["x20", p, s]; st[s][a["status"], b["status"]] += 1
    if a["status"] == b["status"] == "optimal":
        x, y = tk("x20", p, s), tk("x35", p, s)
        if x and y: E.append((p, s, math.log(y / x)))
def ci(E):
    D = collections.defaultdict(list); [D[p].append(d) for p, s, d in E]; P = list(D); q = random.Random(1)
    f = lambda S: math.exp(sum(d for p in S for d in D[p]) / sum(len(D[p]) for p in S)); b = sorted(f(q.choices(P, k=len(P))) for _ in range(4000))
    return "%.3f [%.3f, %.3f] (%d 組)" % (f(P), b[100], b[3899], len(E))
for s in sorted(st): print("種", s, "状態 (20 個, 35 個)", dict(st[s]), ci([e for e in E if e[1] == s]))
print("合計", ci(E)); X = ("mc11", "timtab1", "noswot"); print("3 問を除く", ci([e for e in E if e[0] not in X]))
print("swath1・graph20-20-1rand を除く", ci([e for e in E if e[0] not in ("swath1", "graph20-20-1rand")]))
print("手間の違う組だけ", ci([e for e in E if abs(e[2]) > 1e-5]))
D = collections.defaultdict(list); [D[p].append(d) for p, s, d in E]
print("問題ごと (5% より違うもの):", ", ".join("%s %.2f" % (p, math.exp(sum(v) / len(v))) for p, v in sorted(D.items(), key=lambda z: -sum(z[1]) / len(z[1])) if abs(sum(v) / len(v)) > .05))
