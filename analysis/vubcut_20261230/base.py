"""閉じた差の物差し (元の LP の値と最適値) を ../cutcount_20261230/tab/res.jsonl から引く"""
import json, os
D = os.path.dirname(os.path.abspath(__file__)); B = {}
for l in open(D + "/../cutcount_20261230/tab/res.jsonl"):
    r = json.loads(l)
    if r.get("pt") == "a" and "arm" in r and r.get("zstar") is not None: B[r["p"]] = (r["base"] + r["off_a"], r["zstar"] * r["sense"], r["sense"])
def cl(p, bound):
    z = B.get(p)
    return None if z is None or bound is None or abs(z[1] - z[0]) < 1e-9 else max(-1.0, min(1.0, (bound * z[2] - z[0]) / (z[1] - z[0])))
