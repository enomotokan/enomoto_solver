"""FJLCG1T の比べの集計: python3 analysis/structheur_20261218/agg_f1t.py [種 (既定 1)] [腕 (既定 f1t)]
res_f1t_s*.jsonl を読み、問題ごとに def と f1t を比べる。組は tgt (目標の 84 問) と p58 (f1t_shards.json)。
- 両方解けた問題: 時間の比 f1t/def の幾何平均 (10 秒ずらし) と、ブートストラップの 95% 区間。
- 解けた数、答えの食い違い (両方最適で目的値が違う)。
- 時間切れを含む問題: 最後の目的値の良し悪し (良い・同じ・悪い)、主の積分 (primal integral、0〜600 秒。最良の値は
  2 本の最後の目的値の良い方。相対ギャップ |z − z*| / max(|z|, |z*|)、解がない間は 1)。
"""
import json, math, random, sys
from pathlib import Path
D = Path(__file__).resolve().parent
sh = json.loads((D / "f1t_shards.json").read_text())
grp = {p: "tgt" for p in sh["tgt"]} | {p: "p58" for p in sh["p58"]}
SEED = int(sys.argv[1]) if len(sys.argv) > 1 else 1
# 比べる腕 (既定 f1t。gp の比べは python3 agg_f1t.py 1 gp)。ファイルは res_<腕>_s*.jsonl
B = sys.argv[2] if len(sys.argv) > 2 else "f1t"
R = {}
import re
# ファイル名は res_<腕>_s<分担>[_seed<種>][_<台>].jsonl (台の名は引き取った分、例 res_gp_s5_seed2_FinV.jsonl)。
# 分担 11・12 は gp の直し (README 14.5) の後の版での測り直しなので、61db1664e の比べには入れない
for f in sorted(D.glob(f"res_{B}_s*.jsonl")):
    m = re.fullmatch(rf"res_{B}_s(\d+)(?:_seed(\d+))?(?:_[A-Za-z0-9]+)?\.jsonl", f.name)
    if not m or int(m.group(1)) >= 11 or int(m.group(2) or 1) != SEED:
        continue
    for l in f.read_text().splitlines():
        if l.strip():
            r = json.loads(l)
            R[(r["problem"], r["cfg"])] = r
def gapf(z, zs):
    if z is None or zs is None:
        return 1.0
    d = max(abs(z), abs(zs))
    return 0.0 if d == 0 else min(1.0, abs(z - zs) / d)
def pint(r, zs, tl):
    tr = r["result"].get("trace") or []
    t0, g, s = 0.0, 1.0, 0.0
    for t, z in tr:
        t = min(t, tl)
        s += g * (t - t0)
        t0, g = t, gapf(z, zs)
    return s + g * (tl - t0)
def num(x):
    return x if isinstance(x, (int, float)) and math.isfinite(x) else None
for G in ("tgt", "p58"):
    probs = sorted(p for p in grp if grp[p] == G and (p, "def_t1") in R and (p, f"{B}_t1") in R)
    solved = {c: 0 for c in ("def_t1", f"{B}_t1")}
    ratios, better, same, worse, pis, mism, crash = [], [], 0, [], [], [], []
    for p in probs:
        a, b = R[(p, "def_t1")], R[(p, f"{B}_t1")]
        ra, rb = a["result"], b["result"]
        for c, r in (("def_t1", ra), (f"{B}_t1", rb)):
            solved[c] += r.get("status") in ("optimal", "infeasible")
            if str(r.get("status")).startswith("crash") or r.get("status") in ("not_solved", "fetch_error"):
                crash.append((p, c, r.get("status")))
        za, zb = num(ra.get("objective")), num(rb.get("objective"))
        if ra.get("status") == "optimal" and rb.get("status") == "optimal":
            if za is not None and zb is not None and abs(za - zb) > 1e-6 * max(1.0, abs(za)):
                mism.append((p, za, zb))
            ratios.append((rb["time"] + 10) / (ra["time"] + 10))
            continue
        cand = [z for z in (za, zb) if z is not None]
        if not cand:
            continue
        # 最小化か最大化かは分からないので、trace の向き (最小化形に合わせてある) を使わず、両方の値の良い方を「目的が良くなる向き」で決める
        sense = 1.0
        tra = (ra.get("trace") or []) + (rb.get("trace") or [])
        if len(tra) >= 2 and tra[-1][1] > tra[0][1]:
            sense = -1.0
        zs = min(cand, key=lambda z: sense * z)
        pa, pb = pint(a, zs, a.get("tl", 600)), pint(b, zs, b.get("tl", 600))
        pis.append((p, pa, pb))
        if za is None or (zb is not None and sense * zb < sense * za - 1e-9 * max(1, abs(za))):
            better.append((p, za, zb))
        elif zb is None or sense * zb > sense * za + 1e-9 * max(1, abs(za)):
            worse.append((p, za, zb))
        else:
            same += 1
    print(f"== {G}: {len(probs)} 問")
    print(f"  解けた数 def {solved['def_t1']} / f1t {solved[B + '_t1']}、答えの食い違い {len(mism)} {mism[:5]}、crash など {crash}")
    if ratios:
        lg = [math.log(x) for x in ratios]
        m = math.exp(sum(lg) / len(lg))
        random.seed(1)
        bs = sorted(math.exp(sum(random.choice(lg) for _ in lg) / len(lg)) for _ in range(2000))
        print(f"  両方最適 {len(ratios)} 問: 時間の比 f1t/def {m:.3f} [{bs[50]:.3f}, {bs[1949]:.3f}]、1.25 倍より遅い {sum(x > 1.25 for x in ratios)}、0.8 倍より速い {sum(x < 0.8 for x in ratios)}")
    if pis:
        sa, sb = sum(x[1] for x in pis), sum(x[2] for x in pis)
        print(f"  時間切れを含む {len(pis)} 問: 最後の目的値 f1t が良い {len(better)}・同じ {same}・悪い {len(worse)}、主の積分の和 def {sa:.1f} / f1t {sb:.1f}")
        for p, za, zb in better:
            print(f"    良い {p}: {za} -> {zb}")
        for p, za, zb in worse:
            print(f"    悪い {p}: {za} -> {zb}")
