"""難しい問題の組の比べ: 状態・秒・目的値・下界・最大 RSS (MEMCAP の行の peak rss の最大) を札ごとに並べる。python3 mem_s6.py res.jsonl…"""
import gzip, json, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent; d = {}
for f in sys.argv[1:]:
    for l in open(f): r = json.loads(l); d.setdefault((r["problem"], r["seed"]), {})[r["tag"]] = r
for k, v in d.items():
    for t, r in v.items():
        x = r["result"]; s = gzip.open(D / "logs" / f"{t}_{k[0]}_s{k[1]}.log.gz", "rt").read()
        m = max(map(int, re.findall(r"peak rss (\d+) MB", s)), default=-1); g = lambda z: "-" if z is None else f"{z:.7g}"
        print(f"{k[0]:28s} s{k[1]} {t:6s} {x['status']:12s} {x.get('time') or 0:7.1f}s 壁 {r['wall']:6.1f} n {x.get('nodes')} obj {g(x.get('objective'))} lb {g(x.get('bound'))} rss {m}")
