"""logs/ab/ から、節点あたりの LP の手間を出す: python3 ab_lp.py <ab.jsonl> <問題,…>
反復は RANGECHK の行 (双対単体の全反復)、LP の本数と秒は最後の LPLONG の行 (そこまでの累計)"""
import gzip, json, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent; P = sys.argv[2].split(",")
print("| 問題 | 並べ替え | 腕 | ノード | 反復 | LP の本数 | LP の秒 | 反復/本 | 反復/秒 | 範囲の主単体 (本・秒) |\n|---|---|---|---|---|---|---|---|---|---|")
R = [json.loads(l) for l in open(sys.argv[1])]
for r in sorted((r for r in R if r["p"] in P), key=lambda r: (P.index(r["p"]), r["q"], r["arm"])):
    t = gzip.open(D / f"logs/ab/{r['p']}_{r['q']}_{r['arm']}.log.gz", "rt").read()
    i = re.search(r"dual simplex iterations (\d+)", t); l = re.findall(r"lps (\d+) lpsecs ([\d.]+)", t)
    g = [float(x) for x in re.findall(r"^LPRANGE .*? secs ([\d.]+)", t, re.M)]
    it = int(i[1]) if i else 0; n, s = (int(l[-1][0]), float(l[-1][1])) if l else (0, 0)
    print(f"| {r['p']} | {r['q']} | {r['arm']} | {r['nodes']} | {it} | {n} | {s} | {it / n if n else 0:.0f} | {it / s if s else 0:.0f} | {len(g)}・{sum(g):.1f} |")
