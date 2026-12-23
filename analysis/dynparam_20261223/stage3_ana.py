#!/usr/bin/env python3
"""段 3 (値の半分・既定・2 倍) と試作の比べの共通の集計 (README §4 の物差し)。
  python3 stage3_ana.py 候補の名 res_*.jsonl ...  → 標準出力に表
結果の行は run_dc.py の形 ({"tag": "<候補>_<腕>", "problem", "seed", "result": {...}})。腕の名は自由 (例 half・def・dbl・dyn)。`def` を基準にする。
- 問題ごとの値: 種ごとの (秒 + 10) の相乗平均 (時間切れ・crash は上限の秒として数える)。
- 問題ごとの最良の腕: 値が最小の腕。最小との差が 5% 以内の腕は「並び」(最良に数えない、全部が 5% 以内なら「差なし」)。
- 全体の比: 腕 / def の (問題, 種) の比の相乗平均と、問題で引き直す bootstrap の 95% 区間。
- 「良い値が問題で分かれる」: def 以外の 2 つ以上の腕が、それぞれ 2 問以上で単独の最良 (動的化を考える意味がある)。
  1 つの腕だけが多くの問題で最良なら「定数の直しの候補」と書く。"""
import json, math, random, sys, collections
name = sys.argv[1]; files = sys.argv[2:]
R = collections.defaultdict(dict)  # (問題) -> {(腕, 種): 秒}
for f in files:
    for l in open(f):
        r = json.loads(l)
        if not r["tag"].startswith(name + "_"): continue
        arm = r["tag"][len(name) + 1:]
        res = r["result"]; tl = r.get("tl", 300)
        t = min(res.get("time") or tl, tl) if res.get("status") in ("optimal", "infeasible") else tl
        R[r["problem"]][(arm, r["seed"])] = t
arms = sorted({a for v in R.values() for (a, _) in v}, key=lambda a: (a != "half", a != "def", a != "dbl", a))
gm = lambda xs: math.exp(sum(math.log(x) for x in xs) / len(xs))
best = collections.Counter(); rows = []
for p, v in sorted(R.items()):
    seeds = sorted({s for (_, s) in v})
    val = {a: gm([v[(a, s)] + 10 for s in seeds]) for a in arms if all((a, s) in v for s in seeds)}
    if "def" not in val or len(val) < 2: continue
    m = min(val.values()); near = [a for a in val if val[a] <= 1.05 * m]
    tag = near[0] if len(near) == 1 else ("差なし" if len(near) == len(val) else "並び")
    best[tag] += 1
    rows.append((p, len(seeds), val, tag))
print(f"# {name}: 問題 {len(rows)}・腕 {arms}")
print("| 問題 | 種 | " + " | ".join(arms) + " | 最良 |"); print("|---|---|" + "---|" * len(arms) + "---|")
for p, n, val, tag in rows:
    print(f"| {p} | {n} | " + " | ".join(f"{val[a]-10:.1f}" if a in val else "-" for a in arms) + f" | {tag} |")
print(); print("最良の数:", dict(best))
random.seed(1)
for a in arms:
    if a == "def": continue
    byp = {}
    for p, v in R.items():
        ls = [math.log((v[(a, s)] + 10) / (v[("def", s)] + 10)) for (aa, s) in v if aa == a and ("def", s) in v]
        if ls: byp[p] = ls
    if not byp: continue
    allv = [x for l in byp.values() for x in l]; ps = list(byp); bs = []
    for _ in range(2000):
        smp = [x for q in random.choices(ps, k=len(ps)) for x in byp[q]]; bs.append(math.exp(sum(smp) / len(smp)))
    bs.sort(); print(f"{a}/def: {math.exp(sum(allv)/len(allv)):.3f} [{bs[50]:.3f}, {bs[1949]:.3f}] ({len(ps)} 問, {len(allv)} 組)")
solo = {a: c for a, c in best.items() if a in arms and a != "def"}
if sum(1 for c in solo.values() if c >= 2) >= 2: print("判定: 良い値が問題で分かれる (動的化を考える意味がある)")
elif solo and max(solo.values()) >= max(3, len(rows) // 3): print(f"判定: {max(solo, key=solo.get)} が多くの問題で最良 (定数の直しの候補)")
else: print("判定: 分かれない (既定のままでよい見込み)")
