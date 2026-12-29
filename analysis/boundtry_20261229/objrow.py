"""MPS の目的の行: objrow(道) -> ({列の名前: 分数の係数}, 定数, 最大化か)"""
from fractions import Fraction as F
def objrow(path):
    sec = obj = None; c = {}; k = F(0); mx = False
    for l in open(path, encoding="latin-1"):
        if l[0] == "*" or not l.strip(): continue
        t = l.split()
        if l[0] not in " \t":
            sec = t[0].upper(); mx |= sec == "OBJSENSE" and len(t) > 1 and t[1].upper().startswith("MAX"); continue
        if sec == "OBJSENSE": mx = t[0].upper().startswith("MAX")
        elif sec == "ROWS":
            if obj is None and t[0].upper() == "N": obj = t[1]
        elif sec == "COLUMNS":
            if "'MARKER'" in l: continue
            for a, b in zip(t[1::2], t[2::2]):
                if a == obj: c[t[0]] = c.get(t[0], F(0)) + F(b)
        elif sec == "RHS":
            if len(t) % 2 == 0: t = ["r"] + t
            for a, b in zip(t[1::2], t[2::2]):
                if a == obj: k -= F(b)
        elif sec in ("RANGES", "BOUNDS"): break
    return {n: v for n, v in c.items() if v}, k, mx
