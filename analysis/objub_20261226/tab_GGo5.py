"""GGo5 の OBJUB 計測の表: python3 tab_GGo5.py 結果_raw.jsonl [出力.jsonl]。行ごとに name, arm, T, seed, status, time, objective, best_bound, nodes と、
ログ (analysis/lcgol_20261224/logs) の「OBJUB: solution …」「OBJUB c: …」「OBJUB m: N objective rows removed」「root LP size: rows …」の行 (最初と数) を足す。
問題・T ごとに、腕 / 既定 の (秒+1) の比を種ごとに並べる。"""
import gzip, json, re, sys, math, collections
from pathlib import Path
D = Path(__file__).resolve().parent; L = D.parent / "lcgol_20261224" / "logs"
rows = []
for l in open(sys.argv[1]):
    r = json.loads(l); x = r["result"]; tag = r["tag"]; arm, T = tag.rsplit("_", 1)
    f = L / f"{tag}_{r['problem']}_s{r['seed']}{'' if r['threads'] == 1 else '_t' + str(r['threads'])}_ours.log.gz"
    s = gzip.open(f, "rt").read() if f.exists() else ""
    pick = lambda pat: [m.strip() for m in re.findall(r"^.*" + pat + r".*$", s, re.M)]
    o = dict(name=r["problem"], arm=arm, T=r["threads"], seed=r["seed"], status=x.get("status"), time=x.get("time"), objective=x.get("objective"), best_bound=x.get("bound"), nodes=x.get("nodes"),
             objub_sol=pick(r"OBJUB: solution")[:3], objub_c=pick(r"OBJUB c:")[:3], n_objub_c=len(pick(r"OBJUB c:")), objub_m=pick(r"OBJUB m:")[:3], root_lp=pick(r"root LP size: rows")[:2], max_rss_mb=r.get("max_rss_mb"))
    rows.append(o)
if len(sys.argv) > 2: open(sys.argv[2], "w").write("".join(json.dumps(o, ensure_ascii=False) + "\n" for o in rows))
g = collections.defaultdict(dict)
for o in rows: g[(o["name"], o["T"])][(o["arm"], o["seed"])] = o
for (p, T), v in sorted(g.items()):
    arms = sorted({a for a, _ in v}); seeds = sorted({s for _, s in v}); base = next(a for a in arms if a.endswith("def"))
    print(f"== {p} {T}T")
    for a in arms:
        ts = []; lq = []
        for s in seeds:
            o = v.get((a, s)); b = v.get((base, s))
            if not o: continue
            q = (o["time"] + 1) / (b["time"] + 1) if b else float("nan"); lq.append(math.log(q))
            m = re.search(r"(\d+) objective rows removed", " ".join(o["objub_m"])); 
            ts.append(f"s{s} {o['status'][:4]} {o['time']:.1f}s 比{q:.2f} n{o['nodes']} c{o['n_objub_c']}" + (f" m{m.group(1)}" if m else ""))
        print(f"  {a:9s} 幾何 {math.exp(sum(lq)/len(lq)):.2f} | " + " | ".join(ts))
