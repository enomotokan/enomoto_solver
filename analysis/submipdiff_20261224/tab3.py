"""段 1 の当方の根のサブ MIP の手間の内訳 (`sub-MIP:` の行の TICKS、入れ子も含む。lp・prop・sep・pre・heur・node は回数でなく手間)。python3 tab3.py"""
import gzip, json, re
from pathlib import Path
D = Path(__file__).resolve().parent
for p in dict.fromkeys(json.loads(l)["problem"] for l in open(D / "res1.jsonl")):
    cur = None
    for l in gzip.open(D / f"logs1/{p}_ours.log.gz", "rt"):
        m = re.search(r"sub-MIP dump \S*/(\d+)\.mps", l)
        if m: cur = m[1]; continue
        m = re.search(r"sub-MIP: (\d+) free .* nodes (\d+), .*?, ([\d.]+)s, (\d+) LP iterations, TICKS cpu ([\d.]+) (.*)", l)
        if m and cur:
            w = dict(zip(m[6].split()[::2], map(int, m[6].split()[1::2]))); ks = ("lp", "prop", "sep", "pre", "heur", "node"); s = max(sum(w[k] for k in ks), 1)
            print(f"{p:20s} {cur:>2} 自由 {m[1]:>5} n{m[2]:>4} {m[3]:>6}s 反復 {m[4]:>6} cpu {m[5]} " + " ".join(f"{k} {w[k]/s:.2f}" for k in ks)); cur = None
