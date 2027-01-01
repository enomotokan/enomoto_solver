"""survey.jsonl の表: 固定のあった問題と、手間の大きい問題"""
import json, re
from pathlib import Path
R = [json.loads(l) for l in open(Path(__file__).parent / "survey.jsonl")]; T = []; no = []
for r in R:
    m = re.search(r"rows (\d+) free integer columns (\d+) nonzeros (\d+): zero-cost IPM solved (\w+), -L (\S+), candidates (\d+), fixed (\d+), tightened (\d+), ([\d.]+)s \(work (\S+), presolve work so far (\S+), equality rows (\d+), with zero rhs and mixed signs (\d+)", " ".join(r["z"]))
    if m: g = m.groups(); T.append(dict(p=r["p"], m=int(g[0]), n=int(g[1]), ok=g[3] == "true", L=g[4], cand=int(g[5]), fix=int(g[6]), tight=int(g[7]), s=float(g[8]), w=float(g[9]), pre=float(g[10]), eq=int(g[11]), eq0=int(g[12])))
    else: no.append((r["p"], r["end"], r["wall"]))
def sh(t): print(f"{t['p']:30s} 行 {t['m']:7d} 列 {t['n']:7d} 固定 {t['fix']:6d} ({100*t['fix']/t['n']:5.1f}%) 候補 {t['cand']:6d} 締め {t['tight']:6d} {t['s']:7.2f} 秒 手間/前処理 {t['w']/max(t['pre'],1):6.2f} 等式 {t['eq']/t['m']:.2f} 流れ {t['eq0']/t['m']:.2f} {'' if t['ok'] else '解けず'}")
print(f"記録あり {len(T)} 問、固定あり {sum(t['fix']>0 for t in T)}、締めだけ {sum(t['fix']==0 and t['tight']>0 for t in T)}、内点法が解けず {sum(not t['ok'] for t in T)}; 記録なし {len(no)}")
print("== 固定か締めあり"); [sh(t) for t in sorted(T, key=lambda t: -t['fix']/t['n']) if t['fix'] or t['tight']]
print("== 固定なしで 1 秒以上"); [sh(t) for t in sorted(T, key=lambda t: -t['s']) if not t['fix'] and t['s'] >= 1]
print("== 記録なし", no)
