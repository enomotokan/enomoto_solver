"""balance.py と progdesk.py が使うログの読み"""
import json, re
from logparse import _open
TK = re.compile(r"CUTTK round (\d+) obj (\S+) tk (\S+) rows \d+ nnz \d+ total_tk (\S+) secs (\S+)")
def rd(f):
    P = []; c = None
    for l in _open(f):
        if m := TK.match(l):
            x = (int(m[1]), float(m[2]), float(m[3]) / 1e9, float(m[4]) / 1e9, float(m[5]))
            while P and P[-1][0] >= x[0]: P.pop()
            P.append(x)
        elif l.startswith("CUTSTOP"): c = json.loads(l[8:]); break
    return P, c
def prog(P, i): return any(P[k][1] - P[k - 1][1] > 1e-4 * max(1.0, abs(P[k][1])) for k in range(max(1, i - 4), i + 1))
