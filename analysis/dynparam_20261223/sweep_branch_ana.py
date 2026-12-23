"""sweep_branch.md の集計: python3 sweep_branch_ana.py res.jsonl
値ごとに [判定した回, 半分なら変わる回, 2 倍なら変わる回] (`b_<名>_j/_h/_d`、src/mip/dyncount_branch.rs) を問題で束ねる。
- 判定問: 判定が 10 回以上の問題の数。変わる問: そのうち半分か 2 倍の割合が 1% 以上・10% 以上の問題の数。
- 割合: 判定問の問題ごとの割合の中央値と平均 (回を足すと回の多い問題に偏るので問題の平均を主に見る)、全部の回の割合。"""
import json, statistics as st, sys
R = [json.loads(l) for l in open(sys.argv[1])]
R = [r for r in R if r["dyncount"]]
names = [k[2:-2] for k in R[0]["dyncount"] if k.startswith("b_") and k.endswith("_j")]
print(f"問題 {len(R)}")
for a in ("nosb", "sb"):
    s = [sum(r["dyncount"][f"b_chk_{a}{x}"] for r in R) for x in ("", "_diff")]
    print(f"確かめ ({a}): 付け直した選び {s[0]}・実際と違う {s[1]}")
print("| 値 | 判定した回 | 判定問 | 半分: 全回% | 半分: 問題平均% | 2倍: 全回% | 2倍: 問題平均% | 中央値 (大きい側)% | 変わる問 ≥1% | ≥10% |")
print("|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|")
for n in names:
    T = [(r["problem"], *(r["dyncount"][f"b_{n}_{x}"] for x in "jhd")) for r in R]
    J = sum(t[1] for t in T)
    V = [(p, 100 * h / j, 100 * d / j) for p, j, h, d in T if j >= 10]
    if n in ("rcsmax",): V = [(p, 100 * h / j, 100 * d / j) for p, j, h, d in T if j]
    if not V:
        print(f"| {n} | {J} | 0 | - | - | - | - | - | 0 | 0 |"); continue
    m = [max(v[1:]) for v in V]
    print(f"| {n} | {J} | {len(V)} | {100*sum(t[2] for t in T)/J:.2f} | {st.mean(v[1] for v in V):.1f} | {100*sum(t[3] for t in T)/J:.2f} | {st.mean(v[2] for v in V):.1f} | {st.median(m):.1f} | {sum(x >= 1 for x in m)} | {sum(x >= 10 for x in m)} |")
    if "-v" in sys.argv: print("   ", sorted(((round(max(v[1:]), 1), v[0]) for v in V), reverse=True)[:10])
