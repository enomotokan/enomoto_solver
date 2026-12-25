"""腕ごとの秒・ノード・LP の反復・LP とノードのカットの秒。python3 tab.py res*.jsonl"""
import gzip, json, re, sys
for f in sys.argv[1:]:
    for r in map(json.loads, open(f)):
        x = r["result"]
        if r["solver"] != "ours": print(f'{r["tag"]:12} {r["seed"]} {x["time"]:6.1f} nodes {x["nodes"]}'); continue
        t = gzip.open(f'logs_ab/{r["tag"]}_{r["problem"]}_s{r["seed"]}_ours.log.gz', "rt").read()
        g = lambda p: (re.search(p, t) or [0, "?"])[1]
        print(f'{r["tag"]:12} {r["seed"]} {x["time"]:6.1f} {x["status"]} nodes {x["nodes"]} 根の下界 {x["root_bound"]:.1f} LP反復 {g(r"node LPs .*?iters (\d+)")} 回あたり {g(r"iters \d+ \(([\d.]+)/LP\) LP secs")} LP秒 {g(r"LP secs ([\d.]+)")} ノードカット秒 {g(r"node cut secs ([\d.]+) final")} 強分枝LP {g(r"sb LPs (\d+)")}')
