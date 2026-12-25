"""res_SBQUOT.jsonl の表とまとめ (数え方は summ.py と同じ。回した番目の順、同じ boot で 4 本そろった問題)。引数 M: 終わりの M 問だけ表に出す"""
import collections, json, math, sys
from pathlib import Path
D = Path(__file__).resolve().parent; A = ["def_t1", "highs_t1", "def_t4", "highs_t4"]
O = json.loads((D / "shards.json").read_text())["order"]; SOLU = json.loads((D.parent / "rel240c_20261204/solu.json").read_text())
g = collections.defaultdict(dict); G = {}
for l in (D / "res_SBQUOT.jsonl").read_text().splitlines():
    r = json.loads(l); k = (r["problem"], r.get("boot"))
    if r["result"].get("status") == "fetch_error" or (r["result"].get("status") == "crash" and r["result"].get("returncode") != -9): continue
    g[k][r["cfg"]] = r["result"]
    if len(g[k]) == 4: G[r["problem"]] = g[k]
def st(r): s = str(r.get("status") or "").lower(); return "time_limit" if s == "time limit reached" else s
def ok(r): return st(r) in ("optimal", "infeasible") and (r.get("time") or 0) <= 600  # 600 秒以内に終わった回だけを解けたと数える (HEAD5 12-25 13:34)
def t(r): return min(r.get("time") or 600, 600) if ok(r) else 600.0
def same(a, b): return abs(a - b) <= 1e-6 * max(1, abs(a), abs(b))
P = [p for p in O if p in G]; M = int(sys.argv[1]) if len(sys.argv) > 1 else len(P)
print("| 番目 | 問題 | " + " | ".join(("当方" if a[0] == "d" else "HiGHS") + (" 1T" if a.endswith("1") else " 4T") for a in A) + " |\n|---:|---|---|---|---|---|")
for p in P[-M:]: print(f"| {O.index(p) + 1} | {p} | " + " | ".join(f"{st(G[p][a])} {(G[p][a].get('time') or 0):.1f}" for a in A) + " |")
print(f"\n{len(P)} 問:")
for h in ("t1", "t4"):
    d = [math.log(t(G[p]["def_" + h]) + 10) - math.log(t(G[p]["highs_" + h]) + 10) for p in P]; m = sum(d) / len(d)
    se = math.sqrt(sum((x - m) ** 2 for x in d) / max(len(d) - 1, 1) / len(d))
    print(f"- {h[1]}T: 比 (当方 / HiGHS、秒 + 10) {math.exp(m):.3f} [{math.exp(m - 1.96 * se):.3f}, {math.exp(m + 1.96 * se):.3f}]、解けた数 {sum(ok(G[p]['def_' + h]) for p in P)} 対 {sum(ok(G[p]['highs_' + h]) for p in P)}")
bad = []
for p in P:
    s = SOLU.get(p) or {}; v = s.get("value")
    for a in A:
        r = G[p][a]; o = r.get("objective"); o = o if isinstance(o, (int, float)) and math.isfinite(o) else None
        if s.get("kind") == "inf" and (st(r) == "optimal" or o is not None) or s.get("kind") == "opt" and (st(r) == "infeasible" or st(r) == "optimal" and o is not None and not same(o, v)): bad.append((p, a, st(r), o, v))
        elif s.get("kind") in ("opt", "best") and None not in (o, v) and o < v - 1e-6 * max(1, abs(v)): bad.append((p, a, "既知より良い", o, v))
        if st(r) not in ("optimal", "infeasible", "time_limit"): bad.append((p, a, st(r)))
    for h in ("t1", "t4"):
        x, y = G[p]["def_" + h], G[p]["highs_" + h]
        if {st(x), st(y)} == {"optimal", "infeasible"} or st(x) == st(y) == "optimal" and None not in (x.get("objective"), y.get("objective")) and not same(x["objective"], y["objective"]): bad.append((p, h, x.get("objective"), y.get("objective")))
late = [(p, a, round(G[p][a]["time"], 2)) for p in P for a in A if st(G[p][a]) in ("optimal", "infeasible") and not ok(G[p][a])]
print("- 600 秒を過ぎて終わった回 (解けていない扱い):", late or "なし")
print("- 誤答・異常:", bad or "なし")
