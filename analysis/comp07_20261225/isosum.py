"""腕の切り分け (iso4・iso1・gain4) の集計: 切 (a0) に対する A・K・B の比、否定の回数。python isosum.py"""
import gzip, re, os, io, contextlib
with contextlib.redirect_stdout(io.StringIO()): import newsum
from newsum import *
T.update({15: 2.145})
for f in ("iso4.txt", "iso1.txt", "gain4.txt"):
    if not os.path.exists(f"{W}/{f}"): continue
    for a in ("aA", "aK", "aB"): print("腕", a, end=" "); show(f, "a0", a)
    for n, v in rd(f"{W}/{f}").items():
        for a in ("a0", "aA", "aK", "aB"):
            r = []
            for s in sorted({s for s, _ in v}, key=int):
                j = v[s, a]; L = f"{W}/log_run/{n}_t{j['th']}_s{s}_{a}.log.gz"
                t = gzip.open(L, "rt", errors="replace").read(); m = re.search(r"negations learned as global (\d+) local (\d+) \(first taint\) (\d+)", t)
                r.append(f"{s}:{j['time']:.1f}s/{j['nodes']}/" + ("+".join(m.groups()) if m else "?"))
            print("  ", n, a, " ".join(r))
