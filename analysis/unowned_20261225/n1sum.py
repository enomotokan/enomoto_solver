"""LNSNEED の試しの集計。python3 n1sum.py <res.jsonl> : 解・下界・ノード、サブ MIP の本数と秒、何も返さない本数と秒、解を良くした回数、LNSNEED の行"""
import gzip, json, re, sys
from subroot import P
rows = sorted(map(json.loads, open(sys.argv[1])), key=lambda r: (r["problem"], r["seed"], r["tag"]))
for r in rows:
    q = r["result"]; th = r["threads"]; n = k = need = obj = 0; s = ks = 0.0
    for L in gzip.open(f"logs/{r['tag']}_{r['problem']}_s{r['seed']}{'' if th == 1 else f'_t{th}'}_ours.log.gz", "rt", errors="replace"):
        m = P.search(L)
        if m:
            t = float(m[7]); n += 1; s += t; obj += m[5] != "None"
            if m[3] == "TimeLimit" and m[4] == "0" and m[5] == "None" and m[6] == "-inf" and int(m[8]) > 0: k += 1; ks += t
        need += "LNSNEED:" in L
    print(f"{r['problem']:16s} s{r['seed']} {r['tag']:8s} {q['status']:10s} {q['time']:6.1f}s obj {q['objective']:.9g} bd {q['bound']:.9g} nd {q['nodes']:6d} | sub {n:4d} {s:6.1f}s undone {k:4d} {ks:6.1f}s withobj {obj:4d} LNSNEED {need}")
