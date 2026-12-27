"""rootdiv.py のログで、腕の根の道筋を既定と比べる。python3 cmp.py 腕 [種]
比べるもの: 根の sub-MIP の要約行 (状態・ノード数・目的値・TICKS cpu)、外の incumbent の値と出どころ、SUBSTOP 行、TRSTAT の lb・ub と restarts。
時計の秒は比べない。"""
import gzip, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent / "logs"; A = sys.argv[1]; S = sys.argv[2] if len(sys.argv) > 2 else "1"
def sig(f):
    o = []
    for l in gzip.open(f, "rt"):
        m = re.search(r"sub-MIP: (\d+) free columns of \d+, status (\w+), nodes (\d+), objective (\S+?), .*TICKS cpu ([\d.]+)", l)
        if m: o.append(("sub", *m.groups())); continue
        m = re.search(r"new incumbent (\S+) at node (\d+) \([\d.]+s\) \[(.*)\]", l)
        if m: o.append(("inc", *m.groups())); continue
        if "SUBSTOP:" in l: o.append(("stop", re.sub(r"[\d.]+s", "", l.split("SUBSTOP:")[1]).strip()[:60])); continue
        m = re.search(r"TRSTAT: tree start .* restarts (\d+) lb (\S+) ub (\S+)", l)
        if m: o.append(("tr", *m.groups()))
    return o
n = 0; same = []; div = []
for f in sorted(D.glob(f"def_*_s{S}.log.gz")):
    p = f.name[4:-len(f"_s{S}.log.gz")]; g = D / f"{A}_{p}_s{S}.log.gz"
    if not g.exists(): continue
    a, b = sig(f), sig(g); n += 1
    if a == b: same.append(p); continue
    k = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    div.append(p); print(f"{p}: {k} 番目で分かれる 既定 {a[k] if k < len(a) else '-'} / {A} {b[k] if k < len(b) else '-'}"[:260])
print(f"{n} 問のうち分かれる {len(div)}、同じ {len(same)}"); print("分かれる:", ",".join(div)); print("同じ:", ",".join(same))
