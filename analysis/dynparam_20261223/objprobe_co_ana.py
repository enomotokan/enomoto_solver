"""「c だけ」(co) と def の比 (Gm3w)。python3 objprobe_co_ana.py res.jsonl [全体の問題数 58] [基準の札 def] [比べる札 co]
比は (秒 + 10) の相乗平均 co / def、時間切れは上限の秒。問題で引き直す bootstrap の 95% 区間 (種は問題ごとに平均した対数の比)。
「同じ道筋は 1」: 1T でノード数・目的値・状態が同じ組は比 1 とみる (道筋が同じなら秒の差は台の揺れ)。58 問に直した比は、回さなかった問題 (プロービングが走らず道筋が同じ) を比 1 として足す。"""
import json, math, random, sys, collections
f = sys.argv[1]; N = int(sys.argv[2]) if len(sys.argv) > 2 else 58
BASE = sys.argv[3] if len(sys.argv) > 3 else "def"; ARM = sys.argv[4] if len(sys.argv) > 4 else "co"
sol = {}
for l in open("../../scripts/miplib2017-v31.solu"):
    p = l.split()
    if len(p) >= 3 and p[0] in ("=opt=", "=best="): sol[p[1]] = float(p[2])
R = collections.defaultdict(dict); wrong = []
for l in open(f):
    r = json.loads(l); x = r["result"]; st = x.get("status")
    t = x["time"] if st == "optimal" else float(r["tl"])
    R[(r["problem"], r["seed"], r["threads"])][r["tag"]] = (t, x.get("nodes"), st, x.get("objective"))
    if st == "optimal" and r["problem"] in sol and abs(x["objective"] - sol[r["problem"]]) > 1e-6 * max(1, abs(sol[r["problem"]])): wrong.append((r["problem"], r["seed"], r["tag"]))
per = collections.defaultdict(lambda: [[], []]); same = 0; rows = []
for (p, s, th), d in sorted(R.items()):
    if BASE not in d or ARM not in d: continue
    a, b = d[BASE], d[ARM]
    lr = math.log((b[0] + 10) / (a[0] + 10))
    eq = a[1] == b[1] and a[2] == b[2] and a[3] == b[3]
    same += eq
    per[p][0].append(lr); per[p][1].append(0.0 if eq else lr)
    rows.append(f"{p:20s} s{s} t{th} {BASE} {a[0]:6.1f} ({a[1]}) {ARM} {b[0]:6.1f} ({b[1]}) {math.exp(lr):.2f}{'  同じ道筋' if eq else ''}")
print("\n".join(rows))
def summ(k, pad):
    v = [sum(x[k]) / len(x[k]) for x in per.values()] + [0.0] * pad
    g = math.exp(sum(v) / len(v)); random.seed(1)
    bs = sorted(math.exp(sum(random.choice(v) for _ in v) / len(v)) for _ in range(4000))
    return f"{g:.3f} [{bs[100]:.3f}, {bs[3899]:.3f}]"
n = len(per)
print(f"問題 {n}、組 {len(rows)}、同じ道筋の組 {same}、誤答 {wrong}")
print(f"動いた {n} 問の比: そのまま {summ(0, 0)}、同じ道筋は 1 {summ(1, 0)}")
print(f"{N} 問に直した比: そのまま {summ(0, N - n)}、同じ道筋は 1 {summ(1, N - n)}")
