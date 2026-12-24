"""v031tip の集計。リポジトリの根から: python3 analysis/v031tip_20261224/summ.py
- res_t<T>_s<種>.jsonl を読み、スレッドごとに tip / v031 を出す (1 より小さければ最新版が速い)。
- 比は (秒+10) の幾何平均。解けない回は上限 300 秒。
- 区間: 問題ごとに、種をならした log の比を 1 つの値とし、問題を単位に 平均 ± 1.96 × 標準誤差 (v031cmp の summ.py と同じ形)。
  種ごとの値も出す。両腕がそろった組だけを使う。
- 範囲: 58 問、10teams を除く (参考)、さらに mc11・timtab1・noswot を除く (参考)。
- 解けた数 (最適・実行不能の確定)、食い違い (2 腕とも最適で目的値が相対 1e-6 を超えて違う、最適と実行不能)、
  異常 (crash・killed・fetch_error、上限 + 30 秒を超えた回、warn のある回)、2 腕の台 (cpu 欄) の違い。
- 大きく動いた問題: 種をならした比が 1.5 倍を超えるか 1/1.5 未満、または片方の腕だけ解けた種がある。"""
import glob, json, math, re
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent
R = {}
for f in sorted(glob.glob(str(D / "res_t*_s*.jsonl"))):
    for l in open(f, encoding="utf-8"):
        if not l.strip(): continue
        r = json.loads(l)
        k = (r["problem"], r["threads"], r["seed"], r["arm"])
        if k not in R or str(r["result"].get("status")).lower() not in ("crash", "fetch_error"):
            R[k] = r
def st(r): return str(r["result"].get("status") or "").lower()
def solved(r): return st(r) in ("optimal", "infeasible")
def t(r): return min(r["result"].get("time") or r["tl"], r["tl"]) if solved(r) else r["tl"]
def obj(r):
    v = r["result"].get("objective")
    return v if isinstance(v, (int, float)) and math.isfinite(v) else None
bad, odd = [], []
for (p, th, s, arm), r in sorted(R.items()):
    tag = f"{p} {th}T 種{s} {arm}"
    if st(r) in ("crash", "killed", "fetch_error"): odd.append(f"{tag}: {st(r)}")
    if (r["result"].get("time") or 0) > r["tl"] + 30: odd.append(f"{tag}: {r['result'].get('time'):.0f} 秒 (上限 + 30 を超えた)")
    if r["result"].get("warn"): odd.append(f"{tag}: warn {r['result']['warn'][:2]}")
keys = sorted({k[:3] for k in R})
pairs = [k for k in keys if all(k + (a,) in R for a in ("v031", "tip"))]
for k in pairs:
    a, b = R[k + ("v031",)], R[k + ("tip",)]
    if st(a) == st(b) == "optimal" and obj(a) is not None and obj(b) is not None and abs(obj(a) - obj(b)) > 1e-6 * max(1, abs(obj(a)), abs(obj(b))):
        bad.append(f"{k}: 目的値 v031 {obj(a)} / tip {obj(b)}")
    if {st(a), st(b)} == {"optimal", "infeasible"}:
        bad.append(f"{k}: v031 {st(a)} / tip {st(b)}")
    if a.get("cpu") != b.get("cpu"): odd.append(f"{k}: 台が違う")
print("食い違い:", bad or "なし")
print("異常:", odd or "なし")
EX = [("58 問", set()), ("10teams を除く (参考)", {"10teams"}), ("さらに mc11・timtab1・noswot を除く (参考)", {"10teams", "mc11", "timtab1", "noswot"})]
def ci(v):
    n = len(v); m = sum(v) / n
    if n < 2: return f"{math.exp(m):.3f}"
    se = math.sqrt(sum((x - m) ** 2 for x in v) / (n - 1) / n)
    return f"**{math.exp(m):.3f}** [{math.exp(m - 1.96 * se):.3f}, {math.exp(m + 1.96 * se):.3f}]"
for th in sorted({k[1] for k in pairs}):
    seeds = sorted({k[2] for k in pairs if k[1] == th})
    print(f"\n## {th}T (種 {', '.join(map(str, seeds))}、300 秒)\n")
    lr = defaultdict(dict)
    for (p, t_, s) in pairs:
        if t_ == th: lr[p][s] = math.log((t(R[(p, th, s, 'tip')]) + 10) / (t(R[(p, th, s, 'v031')]) + 10))
    print("| 範囲 | 問題 | " + " | ".join(f"種 {s}" for s in seeds) + " | まとめ (95% 区間) |\n|---|---|" + "---|" * len(seeds) + "---|")
    for name, ex in EX:
        ps = [p for p in lr if p not in ex]
        cols = []
        for s in seeds:
            v = [lr[p][s] for p in ps if s in lr[p]]
            cols.append(f"{math.exp(sum(v) / len(v)):.3f} ({len(v)})" if v else "-")
        allv = [sum(lr[p].values()) / len(lr[p]) for p in ps]
        print(f"| {name} | {len(ps)} | " + " | ".join(cols) + f" | {ci(allv)} |")
    for s in seeds:
        sv = [k for k in pairs if k[1] == th and k[2] == s]
        print(f"\n- 種 {s} の解けた数: v031 {sum(solved(R[k + ('v031',)]) for k in sv)} → tip {sum(solved(R[k + ('tip',)]) for k in sv)} ({len(sv)} 問)")
    print("\n大きく動いた問題 (種をならした比が 1.5 倍を超える・1/1.5 未満、または片方だけ解けた種がある。秒は 種ごとに v031 → tip、* は時間切れ):\n")
    rows = []
    for p in lr:
        g = math.exp(sum(lr[p].values()) / len(lr[p]))
        one = any(solved(R[(p, th, s, 'v031')]) != solved(R[(p, th, s, 'tip')]) for s in lr[p])
        if g > 1.5 or g < 1 / 1.5 or one:
            sec = "; ".join(f"{t(R[(p, th, s, 'v031')]):.0f}{'' if solved(R[(p, th, s, 'v031')]) else '*'} → {t(R[(p, th, s, 'tip')]):.0f}{'' if solved(R[(p, th, s, 'tip')]) else '*'}" for s in sorted(lr[p]))
            rows.append((g, f"| {p} | {g:.3f} | {sec} |"))
    print("| 問題 | 比 | 秒 |\n|---|---|---|")
    for g, row in sorted(rows): print(row)
