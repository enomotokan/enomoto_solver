"""LCGGIVE A の集計: python analysis/lcggive_20261211/summ.py [組 ...]  (既定 lp4 p58 lp1 のうちあるもの)
腕 (n・s・c) ごとに、def との (秒 + 1) の幾何平均の比 (問題ごとに種を平均してから問題をまたいで)、解けた数、時間切れの回の終わりの相対ギャップの比、
木の 0 番のスレッドで LCG の節が使われた数 (`MIP: LCGHARM tree:` の行)、LCG が閉じた回数を出す。"""
import json, math, re, sys
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent
ARMS = ["def", "n", "s", "c"]


def tree(r):
    for l in reversed(r["result"].get("lines", [])):
        if l.startswith("MIP: LCGHARM tree:"):
            return [int(x) for x in re.findall(r"\d+", l)]
    return None


def closed(r):
    return any("LCGTHREAD: closed" in l or '"closed_at": ' in l and '"closed_at": null' not in l for l in r["result"].get("lines", []))


def tm(r):
    return r["result"]["time"] if r["result"].get("status") == "optimal" else r["tl"]


def gap(r):
    res = r["result"]; z, b = res.get("objective"), res.get("bound")
    if res.get("status") == "optimal" or z is None or b is None: return None
    return abs(z - b) / max(1e-9, abs(z))


for st in (sys.argv[1:] or ["lp4", "p58", "lp1"]):
    f = D / f"res_{st}.jsonl"
    if not f.exists(): continue
    R = [json.loads(l) for l in f.read_text().splitlines() if l.strip()]
    opt = defaultdict(set); infe = defaultdict(set)
    for r in R:
        s = r["result"].get("status")
        if s == "optimal": opt[r["problem"]].add(round(r["result"]["objective"], 6))
        if s == "infeasible": infe[r["problem"]].add(r["arm"])
    bad = {p: sorted(v) for p, v in opt.items() if max(v) - min(v) > 1e-6 * max(1, abs(max(v)))}
    bad2 = {p: sorted(infe[p]) for p in infe if p in opt}
    print(f"## {st}: {len(R)} 行、crash {sum(r['result'].get('status') in ('crash', 'killed') for r in R)}、最適値の食い違い {bad or 'なし'}、実行不能と最適の食い違い {bad2 or 'なし'}")
    g = defaultdict(lambda: defaultdict(list))
    for r in R: g[r["problem"]][r["arm"]].append(r)
    for a in ARMS[1:]:
        lr = []; gr = []
        for p, d in g.items():
            if not d.get(a) or not d.get("def"): continue
            seeds = {r["seed"] for r in d[a]} & {r["seed"] for r in d["def"]}
            ra = [r for r in d[a] if r["seed"] in seeds]; rd = [r for r in d["def"] if r["seed"] in seeds]
            m = lambda rs: sum(math.log(tm(r) + 1) for r in rs) / len(rs)
            lr.append((m(ra) - m(rd), p))
            for s in seeds:
                x = [r for r in ra if r["seed"] == s][0]; y = [r for r in rd if r["seed"] == s][0]
                if gap(x) is not None and gap(y) is not None: gr.append(math.log((gap(x) + 1e-6) / (gap(y) + 1e-6)))
        solved = lambda arm: sum(r["result"].get("status") == "optimal" for p in g for r in g[p].get(arm, []))
        lr.sort()
        print(f"  {a}/def: {math.exp(sum(x for x, _ in lr) / len(lr)):.3f} ({len(lr)} 問)、解けた def {solved('def')} {a} {solved(a)}"
              + (f"、時間切れのギャップの比 {math.exp(sum(gr) / len(gr)):.3f} ({len(gr)} 回)" if gr else ""))
        print("    遅い側:", ", ".join(f"{p} {math.exp(x):.2f}" for x, p in lr[-4:][::-1]), "| 速い側:", ", ".join(f"{p} {math.exp(x):.2f}" for x, p in lr[:3]))
    for a in ARMS:
        t = [tree(r) for p in g for r in g[p].get(a, [])]
        t = [x for x in t if x]
        if t:
            s = [sum(x[i] for x in t) for i in range(4)]
            print(f"  {a}: 木の 0 番で LCG の節 入れた {s[0]} 矛盾 {s[1]} 締め {s[2]} 使われた節 {s[3]} (行 {len(t)})、LCG が閉じた回 {sum(closed(r) for p in g for r in g[p].get(a, []))}")
