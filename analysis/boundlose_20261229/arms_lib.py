"""arms.py・final.py が使う: 当方のログの根のカットのラウンドごとの (秒, g, 本数)"""
import gzip, math, re
from pathlib import Path
import split as S
D = Path(__file__).resolve().parent
def root_ours(p, q, a):
    t = gzip.open(D / f"logs/{p}_q{q}_{a}.log.gz", "rt", errors="replace").read(); h = t.split("TRSTAT: tree start")[0]
    c = [(float(s), float(v), int(n)) for n, v, s in re.findall(r"MIP: cut round \d+: (\d+) cuts .*obj ([-\d.e+]+) \(([\d.]+)s\)", h)]
    if not c: return []
    sg = -1 if abs(-c[-1][1] - S.Z[p]) < abs(c[-1][1] - S.Z[p]) else 1; b = math.inf; o = []
    for s, v, n in c: b = min(b, S.g(p, sg * v)); o.append((s, b, n))
    return o
