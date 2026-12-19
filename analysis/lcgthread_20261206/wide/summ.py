"""集計: python analysis/lcgthread_20261206/wide/summ.py [res_s0.jsonl] → 標準出力。
- P (58 問) と見張り (pset2 の guard 19 問、P に含まれる) を分けて、ef / def の解けた数・ずらし 10 秒の幾何平均比 (問題ごとに種の平均の log の比、
  問題の間の平均と 95% 区間)。
- 1.3 倍超の差の問題 (問題ごとの比、または解けた / 解けないが分かれた回): 種ごとの秒と、ef の LCG の秒・役の入れ替え (木へ・LCG へ)・閉じた時刻、
  def の取り分の LCG の秒。
- 誤答: 既知の値 (analysis/candp2_20261203/solu.json) との不一致、同じ回の def と ef の最適値の不一致・最適と実行不能の衝突。"""
import collections, json, math, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[2]
R = {}
for l in open(sys.argv[1] if len(sys.argv) > 1 else D / "res_s0.jsonl"):
    if l.strip():
        r = json.loads(l); R[(r["problem"], r["cfg"], r["seed"])] = r
SOLU = json.loads((WT / "analysis" / "candp2_20261203" / "solu.json").read_text())
GU = {e["problem"] for e in json.loads((WT / "analysis" / "pset2_20261205" / "guard.json").read_text())["problems"]}
def st(r): return str(r["result"].get("status") or "").lower()
def solved(r): return st(r) in ("optimal", "infeasible") and (r["result"].get("time") or 1e9) <= r["tl"] + 1e-6
def t(r): return min(r["result"]["time"], r["tl"]) if solved(r) else r["tl"]
def same(a, b): return abs(a - b) <= 1e-6 * max(1.0, abs(a), abs(b))
keys = sorted({(p, s) for (p, c, s) in R if (p, "def_t4", s) in R and (p, "ef_t4", s) in R})
print(f"行 {len(R)}、組 {len(keys)}、状態 {dict(collections.Counter(st(r) for r in R.values()))}\n")
bad = []
for p, s in keys:
    a, b = R[(p, "ef_t4", s)], R[(p, "def_t4", s)]
    oa, ob = a["result"].get("objective"), b["result"].get("objective")
    if st(a) == st(b) == "optimal" and oa is not None and ob is not None and not same(oa, ob): bad.append(f"{p} 種{s}: ef {oa} 対 def {ob}")
    if {st(a), st(b)} == {"optimal", "infeasible"}: bad.append(f"{p} 種{s}: ef {st(a)} 対 def {st(b)}")
    so = SOLU.get(p)
    for x in (a, b):
        ox = x["result"].get("objective")
        if so and so.get("kind") == "opt" and st(x) == "optimal" and ox is not None and not same(ox, so["value"]): bad.append(f"{p} {x['cfg']} 種{s}: {ox} 対 既知 {so['value']}")
        if so and so.get("kind") == "inf" and st(x) == "optimal": bad.append(f"{p} {x['cfg']} 種{s}: optimal 対 既知 実行不能")
for lab, sel in (("P (58 問)", lambda p: True), ("見張り (pset2 の guard 19 問)", lambda p: p in GU)):
    ks = [(p, s) for p, s in keys if sel(p)]
    byp = collections.defaultdict(list)
    for p, s in ks: byp[p].append(s)
    logs = {p: sum(math.log((t(R[(p, "ef_t4", s)]) + 10) / (t(R[(p, "def_t4", s)]) + 10)) for s in ss) / len(ss) for p, ss in byp.items()}
    v = list(logs.values()); n = len(v); m = sum(v) / n; sd = (sum((x - m) ** 2 for x in v) / (n - 1)) ** 0.5; h = 1.96 * sd / n ** 0.5
    na = sum(solved(R[(p, "ef_t4", s)]) for p, s in ks); nb = sum(solved(R[(p, "def_t4", s)]) for p, s in ks)
    print(f"## {lab}: 回 {len(ks)} ({n} 問)、解けた def {nb} → ef {na}、ずらし 10 秒の幾何平均比 (ef / def) {math.exp(m):.3f} [{math.exp(m - h):.3f}, {math.exp(m + h):.3f}]\n")
    big = [p for p in byp if abs(logs[p]) > math.log(1.3) or any(solved(R[(p, 'ef_t4', s)]) != solved(R[(p, 'def_t4', s)]) for s in byp[p])]
    if big:
        print("| 問題 | 比 | def 秒 (種ごと) | ef 秒 | ef LCG 秒 / 入れ替え (木へ・LCG へ) / 閉じた | def LCG 秒 |")
        print("|---|---:|---|---|---|---|")
        for p in sorted(big, key=lambda q: -logs[q]):
            fs = lambda c: " ・".join(f"{t(R[(p, c, s)]):.1f}" + ("" if solved(R[(p, c, s)]) else "未") for s in byp[p])
            th = lambda s: R[(p, "ef_t4", s)]["result"].get("thread") or {}
            lt = " ・".join(f"{th(s).get('lcg_secs', 0):.1f}/{th(s).get('to_tree', 0)}・{th(s).get('to_lcg', 0)}/{th(s).get('closed_at') or '-'}" for s in byp[p])
            ld = " ・".join(f"{(R[(p, 'def_t4', s)]['result'].get('share') or {}).get('lcg_secs', 0):.1f}" for s in byp[p])
            print(f"| {p} | {math.exp(logs[p]):.2f} | {fs('def_t4')} | {fs('ef_t4')} | {lt} | {ld} |")
        print()
print(f"誤答・食い違い {len(bad)}: {bad[:10]}")
