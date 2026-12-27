"""BINV_KEEP の P58 ×1・q1・q2 (1T・種 1・60 秒、res_bq.jsonl、札 bq_off・bq_on)。比は (秒+10) の幾何平均 (入/切、時間切れは上限の秒)、
95% は問題を 10000 回引き直した bootstrap (3 通りをまとめるときは同じ問題の 3 本を一緒に引く。../frac_20261226/qstd.py と同じ作り)。
解けた数、目的値の食い違い、比の大きい順と小さい順の上位"""
import json, math, random
R = {}
for l in open("res_bq.jsonl"):
    r = json.loads(l); R[(r["problem"], r["tag"])] = r
ok = lambda r: r["result"]["status"] == "optimal"
sec = lambda r: r["result"]["time"] if ok(r) else r["tl"]
def ratio(ps):
    g = {}
    for p in ps: g.setdefault(p.split("__")[0], []).append(math.log((sec(R[(p, "bq_on")]) + 10) / (sec(R[(p, "bq_off")]) + 10)))
    ks = sorted(g); n = sum(map(len, g.values())); rnd = random.Random(1); bs = []
    for _ in range(10000):
        s = [x for _ in ks for x in g[ks[rnd.randrange(len(ks))]]]; bs.append(math.exp(sum(s) / len(s)))
    bs.sort(); return math.exp(sum(x for v in g.values() for x in v) / n), bs[249], bs[9749], n
allp = sorted(p for (p, t) in R if t == "bq_off" and (p, "bq_on") in R)
for v, ps in [("×1", [p for p in allp if "__" not in p]), ("q1", [p for p in allp if p.endswith("__q1")]), ("q2", [p for p in allp if p.endswith("__q2")]), ("3 通り", allp)]:
    g, lo, hi, n = ratio(ps)
    bad = [p for p in ps if ok(R[(p, "bq_off")]) and ok(R[(p, "bq_on")]) and abs(R[(p, "bq_off")]["result"]["objective"] - R[(p, "bq_on")]["result"]["objective"]) > 1e-6 * max(1, abs(R[(p, "bq_off")]["result"]["objective"]))]
    print(f"{v}: {g:.3f} [{lo:.3f}, {hi:.3f}] n={n} 解けた 切 {sum(ok(R[(p, 'bq_off')]) for p in ps)} / 入 {sum(ok(R[(p, 'bq_on')]) for p in ps)} 目的値の食い違い {bad}")
rows = sorted(((sec(R[(p, "bq_on")]) + 10) / (sec(R[(p, "bq_off")]) + 10), p) for p in allp)
print("悪い順:", ", ".join(f"{p} {sec(R[(p,'bq_off')]):.1f}→{sec(R[(p,'bq_on')]):.1f}" for x, p in rows[::-1][:6]))
print("良い順:", ", ".join(f"{p} {sec(R[(p,'bq_off')]):.1f}→{sec(R[(p,'bq_on')]):.1f}" for x, p in rows[:6]))
