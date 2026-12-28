"""主スレッドが眠っていた区間を、その後に出た最初の行ごとに足す: python sleeps.py [最小の秒]"""
import re, sys
from collections import defaultdict
from phases import R
from parts import one
for k in sorted(R):
    if k[1] != "4": continue
    d = defaultdict(float)
    for a, b, i, s in one(k)["_sl"]: d[re.sub(r"[-0-9.e]+", "#", s)[:90]] += i
    for s, v in sorted(d.items(), key=lambda x: -x[1]):
        if v >= float((sys.argv + ["1.5"])[1]) and len(sys.argv) < 3: print(f"{k[0][:20]} s{k[2]} {v:6.1f} {s}")
