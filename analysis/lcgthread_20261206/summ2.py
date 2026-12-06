"""LCGTHREAD 段 2 の集計: python summ2.py [res2.jsonl] → 標準出力。
- 問題・種ごとに def・e・ef の秒 (未 = 300 秒で解けず)、e・ef の LCG の秒・役の入れ替え (木へ / LCG へ)・成果 (LCG / 木)・閉じた時刻、
  ef の葉の証明の行の数・確かめられない葉。
- 腕ごとにずらし 10 秒の幾何平均比 (腕 / def) と 95% 区間、解けた数。"""
import json, math, sys
R = {}
for l in open(sys.argv[1] if len(sys.argv) > 1 else "res2.jsonl"):
    if l.strip():
        r = json.loads(l); R[(r["problem"], r["cfg"], r["seed"])] = r
def solved(r): return r["result"].get("status") in ("optimal", "infeasible") and (r["result"].get("time") or 1e9) <= r["tl"] + 1e-6
def t(r): return min(r["result"]["time"], r["tl"]) if solved(r) else r["tl"]
def f(r): return f"{t(r):.1f}" + ("" if solved(r) else " 未")
def th(r): return r["result"].get("thread") or {}
print("| 問題 | 種 | def | e | ef | e: LCG 秒 / 入れ替え (木へ・LCG へ) / 成果 LCG・木 / 閉じた | ef: LCG 秒 / 入れ替え / 閉じた / 葉の証明・確かめられない |")
print("|---|---|---|---|---|---|---|")
keys = sorted({(p, s) for (p, c, s) in R})
for p, s in keys:
    d, e, ef = R[(p, "def_t4", s)], R[(p, "e_t4", s)], R[(p, "ef_t4", s)]
    a, b = th(e), th(ef)
    cl = lambda x: x.get("closed_at") or "-"
    print(f"| {p} | {s} | {f(d)} | {f(e)} | {f(ef)} | {a.get('lcg_secs')} / {a.get('to_tree')}・{a.get('to_lcg')} / {a.get('p_lcg', 0):.3g}・{a.get('p_tree', 0):.3g} / {cl(a)} | "
          f"{b.get('lcg_secs')} / {b.get('to_tree')}・{b.get('to_lcg')} / {cl(b)} / {b.get('leaf_proofs')}・{b.get('unknown_leaves')} |")
print()
for arm in ("e_t4", "ef_t4"):
    logs = [math.log((t(R[(p, arm, s)]) + 10) / (t(R[(p, "def_t4", s)]) + 10)) for p, s in keys]
    n = len(logs); m = sum(logs) / n; sd = (sum((x - m) ** 2 for x in logs) / (n - 1)) ** 0.5; h = 1.96 * sd / n ** 0.5
    ns = sum(solved(R[(p, arm, s)]) for p, s in keys); nd = sum(solved(R[(p, "def_t4", s)]) for p, s in keys)
    print(f"- {arm[:-3]}: 回 {n}、解けた def {nd} / {ns}、ずらし 10 秒の幾何平均比 {math.exp(m):.3f} [{math.exp(m - h):.3f}, {math.exp(m + h):.3f}]")
