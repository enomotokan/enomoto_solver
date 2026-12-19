"""count.jsonl (隠れた網の数え) の集計: python analysis/hidnet_20261201/agg.py"""
import json, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent
R = [json.loads(l) for l in open(D / "count.jsonl")]


def parse(line):
    g = lambda pat, f=int: f(re.search(pat, line).group(1))
    return {
        "m": g(r"rows (\d+) cols"), "n": g(r"cols (\d+)"), "cand": g(r"cand (\d+)"),
        "inc": g(r"inc rows (\d+)"), "big": g(r"comps>=3 (\d+)"), "big_rows": g(r"comps>=3 \d+ rows (\d+)"), "eq": g(r" eq (\d+)"),
        "arcs2": g(r"arcs2 (\d+)"), "arcs1": g(r"arcs1 (\d+)"), "int_arcs": g(r"int_arcs (\d+)"),
        "fail": g(r"fail '([^']*)'", str), "nets": g(r"nets \[([^\]]*)\]", str), "mcf_rows": g(r"node_rows (\d+)"), "in_inc": g(r"in_inc (\d+)"),
        "new": g(r"new comps (\d+)"), "new_rows": g(r"new comps \d+ rows (\d+)"), "largest": g(r"largest (\d+)"), "new_arcs": g(r"largest \d+ arcs (\d+)"),
        "with_cap": g(r"with_cap (\d+)"), "cap_rows": g(r"cap_rows (\d+)"), "capped": g(r"capped_arcs (\d+)"),
        "ok0": g(r"ok0 (\d+)"), "net": g(r"net ok0 \d+ rows (\d+)"), "extra": g(r"extra (\d+)"), "extra_mcf": g(r"extra_mcf (\d+)"),
        "tnet": g(r"tnet rows (\d+)"), "tver": g(r"verified (\d+)"),
        "t": [float(x) for x in re.search(r"time mcf ([\d.]+) inc ([\d.]+) net ([\d.]+) tnet ([\d.]+)", line).groups()],
    }


ok = [dict(problem=r["problem"], **parse(r["line"])) for r in R if r["line"]]
bad = [(r["problem"], r["status"]) for r in R if not r["line"]]
print(f"問題 {len(R)}、数えた {len(ok)}、数えられなかった {len(bad)}: {bad}")
print(f"MCF が網を見つけた問題 {sum(1 for x in ok if x['nets'])}")
print(f"(A) 行 3 本以上の成分がある問題 {sum(1 for x in ok if x['big'])}")
new = [x for x in ok if x["new"]]
print(f"MCF の節点の行と重ならない成分がある問題 {len(new)}、そのうち容量の行と組める成分がある問題 {sum(1 for x in new if x['with_cap'])}")
print(f"(N) 接続行列の形より増えた問題 {sum(1 for x in ok if x['extra'])}、(A) がネットワーク行列でなかった問題 {sum(1 for x in ok if not x['ok0'])}、(T) の証明書の失敗 {sum(1 for x in ok if not x['tver'])}")
print(f"MCF の節点の行のうち (A) に入った割合: {sum(x['in_inc'] for x in ok)}/{sum(x['mcf_rows'] for x in ok)}")
tt = [sum(x["t"][1:]) for x in ok]
print(f"数えの秒 (inc+net+tnet): 最大 {max(tt):.2f}、合計 {sum(tt):.1f}; 最大の問題 {ok[tt.index(max(tt))]['problem']}")
print()
print("| 問題 | 行 | 列 | MCF (失敗の理由 / 網) | (A) 成分≥3 / 行 / 等式 | 新しい成分 / 行 / 最大 / 弧 | 容量と組める成分 / 容量の行 / 弧 | (N) 増 | (T) 行 |")
print("|---|---|---|---|---|---|---|---|---|")
for x in sorted(ok, key=lambda x: (-x["with_cap"], -x["new_rows"])):
    if not (x["big"] or x["nets"]):
        continue
    mcf = x["nets"] if x["nets"] else x["fail"]
    print(f"| {x['problem']} | {x['m']} | {x['n']} | {mcf} | {x['big']} / {x['big_rows']} / {x['eq']} | {x['new']} / {x['new_rows']} / {x['largest']} / {x['new_arcs']} | {x['with_cap']} / {x['cap_rows']} / {x['capped']} | {x['extra']} | {x['tnet']} |")
