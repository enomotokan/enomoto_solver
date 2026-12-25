"""大きい問題の 4T の比べの表: python3 big_s6.py res… (秒・根の終わり・根の強分枝の 1 回目の秒・ノード数・下界・解・最大メモリ (結果にある名前のまま))"""
import gzip, json, re, sys
R = [json.loads(l) for f in sys.argv[1:] for l in open(f)]
print("問題 種 札 | 秒 | 根の終わり | 根の強分枝 (秒) | ノード | 下界 | 解 | RSS")
for r in sorted(R, key=lambda r: (r["problem"], r["seed"], r["tag"])):
    t = gzip.open(f"logs/{r['tag']}_{r['problem']}_s{r['seed']}.log.gz", "rt").read(); q = r["result"]
    e = re.search(r"SHRINK root end: restart \d+, t ([\d.]+)s", t); sb = re.findall(r"root node strong branching: \d+ candidates, ([\d.]+)s", t)
    rss = next((q[k] for k in q if "rss" in k.lower() and q[k]), None)
    f = lambda v: "-" if v is None else f"{v:.8g}"
    print(r["problem"], r["seed"], r["tag"], "|", r["wall"], "|", e[1] if e else "-", "|", sb[0] if sb else "-", "|", q.get("nodes"), "|", f(q.get("bound")), "|", f(q.get("objective")), "|", rss)
