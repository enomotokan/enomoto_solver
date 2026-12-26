"""大きい問題の直列の走 (res_k_big.jsonl) を問題ごとに並べる: python3 big_ana.py [res]"""
import json, sys, collections
d = collections.defaultdict(dict)
for r in map(json.loads, open(sys.argv[1] if len(sys.argv) > 1 else "res_k_big.jsonl")): d[(r["problem"], r["seed"])][r["tag"]] = r
f = lambda v: "-" if v is None else f"{v:.6g}"
for (p, s), t in d.items():
    print(p, s)
    for k, r in t.items():
        q = r.get("result", r)
        print(f"   {k:6} {q.get('status')} 壁 {r.get('wall')} 求解 {f(q.get('time'))} n {q.get('nodes')} 解 {f(q.get('objective'))} 下界 {f(q.get('bound'))} 根LP {f(q.get('root_lp_time'))} RSS {r.get('max_rss_mb') or (r.get('rss_kb') or 0)/1024:.0f} MB")
