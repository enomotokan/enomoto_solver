"""LCGHARM の直しの比べの集計: python analysis/lcgharm_20261210/summ2.py
組ごと・腕ごとに、(秒 + 1) の幾何平均の w との比 (問題ごとに種を平均してから問題をまたいで幾何平均)、解けた数、
時間切れの回の終わりの相対ギャップ、LCG の秒、w の突き合わせ (相対の差の最大)、c の数を出す。"""
import json, math, re
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent
R = [json.loads(l) for l in (D / "res2.jsonl").read_text().splitlines() if l.strip()]
opt = defaultdict(set)
for r in R:
    if r["result"].get("status") == "optimal": opt[r["problem"]].add(r["result"]["objective"])
bad = {p: sorted(v) for p, v in opt.items() if max(v) - min(v) > 1e-6 * max(1.0, abs(max(v)))}
print("最適値の食い違い:", bad or "なし", "| crash/killed:", sum(r["result"].get("status") in ("crash", "killed") for r in R))
def hf(l):
    """`LCGHARM flips:` の行の数の欄 (行は 3000 字で切ってあるので、JSON としては読まずに頭の欄だけ拾う)"""
    return {k: float(v) for k, v in re.findall(r'"(\w+)": ([-+0-9.e]+)', l.split('"log"')[0])}

wmax = 0.0; wchk = 0
for r in R:
    for l in r["result"].get("lines", []):
        if l.startswith("LCGHARM flips: "):
            j = hf(l); wchk += j.get("w_checks", 0); wmax = max(wmax, j.get("w_maxrel", 0.0))
print(f"w の突き合わせ: {wchk} 回、相対の差の最大 {wmax:.3e}")

def tm(r):
    res = r["result"]
    return res["time"] if res.get("status") == "optimal" else r["tl"]

def gap(r):
    res = r["result"]; z, b = res.get("objective"), res.get("bound")
    if res.get("status") == "optimal" or z is None or b is None: return None
    return abs(z - b) / max(1e-9, abs(z))

def lcg(r):
    s = 0.0
    for l in r["result"].get("lines", []):
        if l.startswith("LCGTHREAD: {"): s += hf(l).get("lcg_secs", 0)
    return s

def harm(r, k):
    s = 0
    for l in r["result"].get("lines", []):
        if l.startswith("LCGHARM flips: "): s += hf(l).get(k, 0)
    return s

g = defaultdict(list)
for r in R: g[(r["set"], r["problem"], r["arm"])].append(r)
for st in ("vol", "watch", "lcgproof", "p58"):
    probs = sorted({k[1] for k in g if k[0] == st})
    if not probs: continue
    arms = [a for a in ("def", "w", "wp", "wc", "wpc") if any((st, p, a) in g for p in probs)]
    print(f"\n## {st} ({len(probs)} 問)")
    # 全部の腕で同じ種がそろった問題だけ比べる
    tot = defaultdict(list)
    rows = []
    for p in probs:
        seeds = set.intersection(*[{r["seed"] for r in g.get((st, p, a), [])} for a in arms])
        if not seeds: continue
        line = [p, f"種{len(seeds)}"]
        for a in arms:
            rs = [r for r in g[(st, p, a)] if r["seed"] in seeds]
            m = math.exp(sum(math.log(tm(r) + 1) for r in rs) / len(rs))
            tot[a].append(math.log(m))
            gp = [x for x in (gap(r) for r in rs) if x is not None]
            line.append(f"{a} {m - 1:6.1f}s 解{sum(r['result'].get('status') == 'optimal' for r in rs)} LCG{sum(lcg(r) for r in rs) / len(rs):5.1f}"
                        + (f" gap{sum(gp) / len(gp):.2e}" if gp else ""))
        rows.append(" | ".join(line))
    for l in rows: print(l)
    base = "w" if "w" in arms else arms[0]
    print("全体 (秒+1 の幾何平均の w との比):", ", ".join(f"{a} {math.exp(sum(tot[a]) / len(tot[a]) - sum(tot[base]) / len(tot[base])):.3f}" for a in arms), f"({len(tot[base])} 問)")
    for a in ("wc", "wpc"):
        if a in arms:
            rs = [r for p in probs for r in g.get((st, p, a), [])]
            print(f"  {a}: c で持ったまま待って木に戻った {sum(harm(r, 'held_back') for r in rs)}、待った後に手放した {sum(harm(r, 'held_then_donated') for r in rs)}、手放したノード {sum(harm(r, 'donate_nodes') for r in rs)}")
    for a in ("w", "wp"):
        if a in arms:
            rs = [r for p in probs for r in g.get((st, p, a), [])]
            print(f"  {a}: 手放したノード {sum(harm(r, 'donate_nodes') for r in rs)}")
