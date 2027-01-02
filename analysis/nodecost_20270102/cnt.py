"""計装の数えの表 (結果の出ない仕事の件数)。python3 cnt.py <結果.jsonl> [nc|nc4]"""
import json, sys
from parts import load
O, A = sys.argv[1], (sys.argv[2:] or ["nc"])[0]
r = lambda a, b: f"{100*a/b:.0f}%" if b else "-"
print("| 問題 | 節 | 輪/節 | 1 輪の係数 | 締めの候補が出ない輪 | 締めの連鎖で取り込む列/節 | 証明: 捨てるまで未使用 | 残りのうち未使用 | 衝突の節: 捨てるまで未使用 | 残りのうち未使用 | LCG の節: 渡した数 | うち使われた | カット: 足した | 効いた |\n|" + "---|"*14)
for d in map(json.loads, open(O)):
    if d["arm"] != A: continue
    c = load(f"{O}.log/{d['p']}.{A}.s{d['seed']}.txt")[2]; n = max(c["nodes"], 1); g = c.__getitem__
    print("|", " | ".join(map(str, (d["p"], c["nodes"], f"{g('pf_loop')/n:.1f}", f"{g('pf_coef')/max(g('pf_loop'),1):.0f}", r(g('pf_loop')-g('pf_lhit'), g('pf_loop')), f"{g('pf_abs')/n:.1f}",
        r(g('pf_dead_unused'), g('pf_dead_unused')+g('pf_dead_used')), r(g('pf_live_unused'), g('pf_live_unused')+g('pf_live_used')), r(g('cl_dead_unused'), g('cl_dead_unused')+g('cl_dead_used')), r(g('cl_live_unused'), g('cl_live_unused')+g('cl_live_used')), g('lcg_in'), r(g('lcg_used'), g('lcg_in')), g('cut_added'), r(g('cut_tight'), g('cut_added'))))), "|")
