"""python3 pool.py <jsonl> <問題,...|all>: 組をまとめた 秒・1 ノード当たりの秒・ノード数の比 (直し + PURGE ÷ 元) と 95% の幅"""
import json, math, sys
T = {6: 2.571, 9: 2.306, 12: 2.201, 18: 2.110, 30: 2.045}
R = {tuple(x["key"]): x for x in map(json.loads, open(sys.argv[1]))}
sel = None if sys.argv[2] == "all" else sys.argv[2].split(",")
for nm, g in (("秒", lambda x: x["time"]), ("秒/ノード", lambda x: x["time"] / max(x["nodes"], 1)), ("ノード", lambda x: max(x["nodes"], 1))):
    L = [math.log(g(R[k[:3] + ("purge",)]) / g(R[k])) for k in R if k[3] == "base" and (not sel or k[0] in sel)]
    n = len(L); m = sum(L) / n; s = (sum((x - m) ** 2 for x in L) / (n - 1) / n) ** .5
    print(sys.argv[2], nm, n, "組 %.3f [%.3f, %.3f]" % tuple(math.exp(m + c * s) for c in (0, -T[n], T[n])))
