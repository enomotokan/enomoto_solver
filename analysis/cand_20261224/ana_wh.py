"""候補 w・h を「入れるだけ」で見る比べの集計。python3 ana_wh.py
- 結果: res_wh_s678_FKBv.jsonl・res_wh_s910_Eug.jsonl。判断の数: cand_s678_FKBv.jsonl (cnt_cand.py)・cand_s910_Eug.jsonl。
- 秒は時間切れなら上限 (300)。比は (秒 + 10) の相乗平均の +候補 / A (B は A / B ではなく B / A)。組の対数比を問題ごとに平均し、問題で平均する。
- 区間は問題で引き直す bootstrap の 95% (1 万回、種 1)。
- 58 問に直した比: 働く問題の対数比の和を 58 で割る (働かない問題は 1)。
- 判断が出た組: w は A か +w の走で `CAND w ... DIFF` が 1 行以上、h は A の走で `CAND h ... run` か +h の走で `skipped` が 1 行以上。
  同じ組の B / A も出す (同じ組での揺れの物差し)。
- 誤答: 同じ (問題, 種) で optimal の腕どうしの目的値が 1e-6 (相対) より離れたら数える。"""
import json, math, random
from pathlib import Path
D = Path(__file__).resolve().parent
W = json.load(open(D.parent / "essence_20261224/works.json"))
R, C = {}, {}
for f in ("res_wh_s678_FKBv.jsonl", "res_wh_s910_Eug.jsonl"):
    if not (D / f).exists(): continue
    for l in open(D / f):
        r = json.loads(l); x = r["result"]; ok = x.get("status") == "optimal"
        R.setdefault((r["problem"], r["seed"]), {})[r["tag"][3:]] = dict(
            t=x.get("time") if ok else r["tl"], ok=ok, st=x.get("status"), n=x.get("nodes"), obj=x.get("objective"))
for f in ("cand_s678_FKBv.jsonl", "cand_s910_Eug.jsonl"):
    if not (D / f).exists(): continue
    for l in open(D / f):
        c = json.loads(l); C[(c["tag"][3:], c["problem"], c["seed"])] = c
def lr(a, b): return math.log(b["t"] + 10) - math.log(a["t"] + 10)
def boot(v):
    random.seed(1); n = len(v)
    bs = sorted(math.exp(sum(random.choice(v) for _ in range(n)) / n) for _ in range(10000))
    return bs[250], bs[9749]
def summ(per):
    v = [sum(x) / len(x) for x in per.values() if x]
    if not v: return "なし"
    lo, hi = boot(v); return f"{math.exp(sum(v) / len(v)):.3f} [{lo:.3f}, {hi:.3f}] (問題 {len(v)}、組 {sum(map(len, per.values()))})"
def fired(x, p, s):
    a, b = C.get(("A", p, s)), C.get((x, p, s))
    if a is None or b is None: return None
    return (a["w_diff"] > 0 or b["w_diff"] > 0) if x == "w" else (a["h_run"] > 0 or b["h_skipped"] > 0)
seeds = sorted({s for _, s in R})
print(f"種 {seeds}、(問題, 種) {len(R)} 組")
# 誤答
bad = []
for (p, s), A in sorted(R.items()):
    o = [(k, v["obj"]) for k, v in A.items() if v["ok"] and v["obj"] is not None]
    for k, v in o:
        if abs(v - o[0][1]) > 1e-6 * max(1.0, abs(o[0][1])): bad.append((p, s, o)); break
print("目的値の食い違い:", bad or "なし")
for x in ("B", "w", "h"):
    P = sorted(set(W["w"]) | set(W["h"])) if x == "B" else W[x]
    per, perf, perfB, sol = {}, {}, {}, {"A": 0, x: 0}; nf = nmiss = 0; same = 0
    rows = {}
    for p in P:
        for s in seeds:
            S = R.get((p, s), {})
            if "A" not in S or x not in S: continue
            v = lr(S["A"], S[x]); per.setdefault(p, []).append(v)
            sol["A"] += S["A"]["ok"]; sol[x] += S[x]["ok"]
            same += (S["A"]["st"], S["A"]["n"], S["A"]["obj"]) == (S[x]["st"], S[x]["n"], S[x]["obj"])
            if x == "B": continue
            f = fired(x, p, s)
            if f is None: nmiss += 1; continue
            rows.setdefault(p, []).append((s, f, v))
            if f:
                nf += 1; perf.setdefault(p, []).append(v)
                if "B" in S: perfB.setdefault(p, []).append(lr(S["A"], S["B"]))
    print(f"\n== {'B / A' if x == 'B' else '+' + x + ' / A'}: 解けた A {sol['A']} / {x} {sol[x]}、道筋が同じ組 {same}")
    print("  働く問題:", summ(per))
    v = [sum(a) / len(a) for a in per.values()]
    print(f"  58 問に直した比: {math.exp(sum(v) / 58):.4f}")
    if x == "B":
        allv = sorted(abs(t) for a in per.values() for t in a)
        q = lambda f: math.exp(allv[min(len(allv) - 1, int(f * len(allv)))])
        sd = math.sqrt(sum(t * t for t in allv) / len(allv))
        print(f"  組ごとの |対数比|: 中央 ×{q(0.5):.3f}、9 割 ×{q(0.9):.3f}、最大 ×{math.exp(allv[-1]):.3f}、二乗平均の平方根 {sd:.3f}")
        continue
    print(f"  判断が出た組 {nf} (数えられない組 {nmiss}): {summ(perf)}")
    print(f"    同じ組の B / A: {summ(perfB)}")
    print("  問題ごと (比、判断が出た組 / 組、出た組だけの比):")
    for p in sorted(per, key=lambda p: sum(per[p]) / len(per[p])):
        rr = rows.get(p, []); fv = [t for _, f, t in rr if f]
        print(f"    {p:20s} {math.exp(sum(per[p]) / len(per[p])):.3f}  {len(fv)}/{len(per[p])}"
              + (f"  {math.exp(sum(fv) / len(fv)):.3f}" if fv else ""))
