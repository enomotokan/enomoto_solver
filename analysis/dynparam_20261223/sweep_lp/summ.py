"""LP の領域の数え (sweep_lp.md) の集計: python3 summ.py [res*.jsonl ...]。鍵ごとに、和・その鍵が正の問題の数・基準の鍵 (同じ組の先頭) に対する割合・問題ごとの割合の中央値と最大。"""
import glob, json, re, statistics as st, sys
from pathlib import Path
D = Path(__file__).resolve().parent
src = (D.parents[2] / "src/mip/dyncount_lp.rs").read_text()
blk = src.split("Table::new([\n")[1].split("]);")[0]
groups = [re.findall(r'"(\w+)"', l) for l in blk.splitlines() if l.strip()]
rows = {}
for f in sys.argv[1:] or sorted(glob.glob(str(D / "res_lpc2_*.jsonl"))):
    for r in map(json.loads, open(f)):
        if r.get("dyncount"): rows[r["problem"]] = r["dyncount"]
        else: print("数えなし:", r["problem"], r["result"].get("status"))
print("問題", len(rows))
BASE = {"m_lt150": "lp_iters", "n_lt50k": "lp_iters", "stall_half": "lp_solves", "gi_half": "lp_iters", "plat_half": "lp_solves", "plrel_half": "lp_iters", "degen_5": "lp_iters",
        "disc_1": "lp_iters", "pert_calls": "lp_solves", "reu_us": "lp_us", "xb_us": "lp_us", "dd_us": "lp_us", "cut_us": "lp_us", "rt_dense": "lu_full", "prim_iters": "lp_iters", "ftmax_half": "lp_iters", "seq_half": "seq_entry"}
for g in groups:
    base = g[0]
    for k in g:
        if k in BASE:
            b = BASE[k]
            if k == g[0]: base = b
        else: b = base
        tot = sum(d[k] for d in rows.values()); tb = sum(d[b] for d in rows.values())
        rat = [(d[k] / d[b], p) for p, d in rows.items() if d[b]]
        top = sorted(rat, reverse=True)[:3]
        print(f"{k:16s} 和 {tot:>13d}  問題 {sum(d[k] > 0 for d in rows.values()):2d}  /{b} {tot / tb if tb else 0:.4f}  中央 {st.median([x for x, _ in rat]) if rat else 0:.4f}  1%超 {sum(x > .01 for x, _ in rat):2d} 10%超 {sum(x > .1 for x, _ in rat):2d}  " + " ".join(f"{p}:{x:.3f}" for x, p in top if x > 0))
