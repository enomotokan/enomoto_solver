"""始点の上限なしの広がりの集計: python3 spread.py <run.py の出力.jsonl> <腕> <秒>
PATHSTART の行を根・部分問題・木 (light) に分け、呼び出しの数、始点の最大、1000 本目までと全部の秒の和、
選抜に残りうるカットの数 (h1000/h) を出す。始点が 1000 を超えた問題だけ。秒は全スレッドの和 (壁の秒ではない)。"""
import gzip, json, sys
from pathlib import Path
D = Path(__file__).resolve().parent
rows = []; n = 0
for r in map(json.loads, open(sys.argv[1])):
    f = D / "logs" / f"{r['p']}_{r['arm']}_s{r['seed']}_t{r['threads']}_tl{r['tl']}.log.gz"; n += 1
    ag = {}
    for l in gzip.open(f, "rt", errors="replace"):
        if not l.startswith("PATHSTART "): continue
        try: j = json.loads(l[10:])
        except ValueError: continue
        a = ag.setdefault("sub" if j["sub"] else "木" if j["light"] else "根", [0, 0, 0, 0.0, 0.0, 0, 0])
        a[0] += 1; a[1] += j["starts"] > 1000; a[2] = max(a[2], j["starts"]); a[3] += j["t1000"]; a[4] += j["t"]; a[5] += j["h1000"]; a[6] += j["h"]
    for k, a in ag.items():
        if a[2] > 1000: rows.append((a[4] - a[3], r["p"], k, a, r["result"]["status"], r["result"].get("nodes")))
print(f"{n} 問中、始点が 1000 を超えた問題 {len({x[1] for x in rows})}")
print(f"{'問題':28s}{'場所':4s}{'呼出':>7s}{'>1000':>7s}{'始点最大':>9s}{'t1000':>8s}{'t全部':>8s}{'h1000':>7s}{'h':>7s}  状態 ノード")
for d, p, k, a, s, nd in sorted(rows, reverse=True): print(f"{p:28s}{k:4s}{a[0]:7d}{a[1]:7d}{a[2]:9d}{a[3]:8.2f}{a[4]:8.2f}{a[5]:7d}{a[6]:7d}  {s} {nd}")
