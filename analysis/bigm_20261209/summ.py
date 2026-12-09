"""bigmscan2.py の結果の集計: python analysis/bigm_20261209/summ.py → summ.txt (Markdown)。
集合 (P58・lcgproof・miplib240) ごとに、大 M の条件つきの式のある問題の数と、型 (vub・prec・multi・gen × 境界で確かめた bnd / 境界のない unb) ごとの問題の数。
問題ごとの表は、大 M の行の非零が全体の 1 割以上の問題を、主な型と一緒に出す。"""
import json
from collections import Counter
from pathlib import Path
D = Path(__file__).resolve().parent
R = [json.loads(l) for l in open(D / "scan.jsonl_0")]
T = ["vub", "prec", "multi", "gen"]
def main(r):
    c = {t: r.get(f"{t}_bnd", 0) + r.get(f"{t}_unb", 0) for t in T}
    return max(c, key=c.get)
print("# 大 M の条件つきの式の数え上げ (bigmscan2.py、元の問題)\n")
for s in ("P58", "lcgproof", "miplib240"):
    rs = [r for r in R if s in r["sets"] and "error" not in r]
    h = [r for r in rs if r.get("rows", 0)]
    big = [r for r in h if r["bigm_nnz"] >= 0.1 * r["nnz"]]
    tc = Counter(); mc = Counter(main(r) for r in h)
    for r in h:
        for t in T:
            for k in ("bnd", "unb"):
                if r.get(f"{t}_{k}"): tc[f"{t}_{k}"] += 1
    print(f"## {s} ({len(rs)} 問)\n")
    print(f"- 大 M の行がある: {len(h)} 問 (非零の 1 割以上: {len(big)} 問)")
    print("- 型ごとの問題の数 (行が 1 本でもある): " + "、".join(f"{k} {tc[k]}" for k in sorted(tc)))
    print("- 主な型 (行の数が最も多い型) ごとの問題の数: " + "、".join(f"{t} {mc[t]}" for t in T))
    print(f"- 境界より緩い M (係数の締めで縮む) がある: {sum(1 for r in h if r.get('loose'))} 問")
    print(f"- 順序の選言の対 (prec の行が両向きにそろう列の対) がある: {sum(1 for r in h if r['disj_pairs'])} 問 "
          f"(1 つの y で両向き {sum(1 for r in h if r['disj_same_y'])} 問、2 つの y {sum(1 for r in h if r['disj_two_y'])} 問、"
          f"そのうち y_ij + y_ji の行がある {sum(1 for r in h if r['disj_two_y_with_pair_row'])} 問)\n")
print("## 大 M の行の非零が全体の 1 割以上の問題\n")
print("| 問題 | 集合 | 行 | 非零の割合 | 主な型 | 型の内訳 | 緩い M | 選言の対 (1 つの y / 2 つの y / 対の行あり) |")
print("|---|---|---|---|---|---|---|---|")
for r in sorted((r for r in R if r.get("rows") and r["bigm_nnz"] >= 0.1 * r["nnz"]), key=lambda r: -r["bigm_nnz"] / r["nnz"]):
    br = "、".join(f"{t}_{k} {r[f'{t}_{k}']}" for t in T for k in ("bnd", "unb") if r.get(f"{t}_{k}"))
    print(f"| {r['problem']} | {','.join(r['sets'])} | {r['rows']} | {100 * r['bigm_nnz'] / r['nnz']:.0f}% | {main(r)} | {br} | {r.get('loose', 0)} | "
          f"{r['disj_pairs']} ({r['disj_same_y']} / {r['disj_two_y']} / {r['disj_two_y_with_pair_row']}) |")
