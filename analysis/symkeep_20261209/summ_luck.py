"""SYMKEEP の運の計測 (res_luck_A/B.jsonl) の集計: python summ_luck.py
- 60 秒: (問題, 種) ごとに def と cx を組にする。両方最適の組で秒の比 cx/def の幾何平均 (種ごと・全部)、
  問題ごとに 3 種の比の幾何平均をとり、問題を単位にした bootstrap の 95% 区間 (種 0 の乱数、2 万回)。解けた数・状態の食い違いも出す。
- 群が大きくなった問題 (ns1116954・mas74・mas76・ns1208400) と noswot: 種ごとの秒と、300 秒の 1 回ずつ。"""
import json, math, random
from pathlib import Path
D = Path(__file__).resolve().parent
rows = []
for s in "AB":
    f = D / f"res_luck_{s}.jsonl"
    if f.exists():
        rows += [json.loads(l) for l in f.read_text().splitlines() if l.strip()]
by = {(r["problem"], r["seed"], r["tl"], r["tag"]): r["result"] for r in rows}
gm = lambda v: math.exp(sum(map(math.log, v)) / len(v)) if v else float("nan")
st = lambda r: r.get("status")
tm = lambda r: max(r.get("time") or 0.0, 0.01)
print("行", len(rows), "版", sorted({r["commit"] for r in rows}), "crash", sum(st(r["result"]) == "crash" for r in rows))
probs = sorted({k[0] for k in by if k[2] == 60})
solved = {t: sum(st(by[k]) in ("optimal", "infeasible") for k in by if k[2] == 60 and k[3] == t) for t in ("def", "cx")}
print("60 秒: 問題", len(probs), "解けた数 (最適・実行不能の証明)", solved)
per_prob, per_seed = {}, {1: [], 2: [], 3: []}
diff = []
for p in probs:
    for s in (1, 2, 3):
        a, b = by.get((p, s, 60, "def")), by.get((p, s, 60, "cx"))
        if not a or not b:
            continue
        if st(a) != st(b):
            diff.append(f"{p} 種 {s}: def {st(a)} {tm(a):.1f} 秒 / cx {st(b)} {tm(b):.1f} 秒")
        if st(a) == st(b) and st(a) in ("optimal", "infeasible"):
            r = tm(b) / tm(a)
            per_seed[s].append(r)
            per_prob.setdefault(p, []).append(r)
for s in (1, 2, 3):
    print(f"種 {s}: 両方解けた {len(per_seed[s])} 組、比 cx/def の幾何平均 {gm(per_seed[s]):.3f}")
allr = [x for v in per_seed.values() for x in v]
print(f"全部: {len(allr)} 組、幾何平均 {gm(allr):.3f}")
pp = {p: gm(v) for p, v in per_prob.items()}
ks = sorted(pp)
rnd = random.Random(0)
bs = sorted(gm([pp[rnd.choice(ks)] for _ in ks]) for _ in range(20000))
print(f"問題ごと (3 種の幾何平均) {len(ks)} 問: 幾何平均 {gm(list(pp.values())):.3f}、95% 区間 [{bs[500]:.3f}, {bs[19499]:.3f}]")
print("問題ごとの比 (大きい順):", ", ".join(f"{p} {pp[p]:.2f}" for p in sorted(ks, key=lambda p: -pp[p])[:8]))
print("状態の食い違い:", *diff, sep="\n  ") if diff else print("状態の食い違い: なし")
print("群が大きくなった問題と noswot:")
for p in ("ns1116954", "mas74", "mas76", "ns1208400", "noswot"):
    for tl in (60, 300):
        seeds = (1, 2, 3) if tl == 60 else (1,)
        cells = []
        for s in seeds:
            a, b = by.get((p, s, tl, "def")), by.get((p, s, tl, "cx"))
            if a and b:
                cells.append(f"種 {s} def {st(a)[:3]} {tm(a):.1f} / cx {st(b)[:3]} {tm(b):.1f}")
        if cells:
            print(f"  {p} {tl} 秒: " + "; ".join(cells))
