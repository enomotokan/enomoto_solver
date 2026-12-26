"""最後までの走のログから、(1) 最初の根の終わりの秒・再スタートの秒、(2) 2 段目の最初の K 周と全体の伸び・手間を腕ごとに出す。python3 rounds.py
時計: 手間の秒 = CUTFLAT の LP の秒 (その周の LP)、経過 = 行末の (…s)。伸び = 目的値の差 ÷ |2 段目に入る前の目的値 − 根の LP| の %。"""
import gzip, json, re, collections
P = ["nexp-150-20-8-5","neos-4387871-tavua","lotsize","dws008-01","n5-3","app1-1","a1c1s1","b1c1s1","b2c1s1","beasleyC1"]
RES = {(r["problem"], r["seed"], r["tag"]): r["result"] for r in map(json.loads, open("res_full.jsonl"))}
rx = re.compile(r"MIP: cut round (\d+): (\d+) cuts \(of (\d+), sep ([\d.]+)s, LP (\d+) iters\), LP rows (\d+) .*?obj (\S+) \(([\d.]+)s\)")
m = lambda v: sum(v) / len(v) if v else float("nan")
def one(p, s, t):
    X = gzip.open(f"logs/{t}_{p}_s{s}_ours.log.gz", "rt", errors="replace").read()
    r = []; first = None; rs = None
    for l in X.splitlines():
        q = rx.match(l)
        if q and first is None and (not r or int(q[1]) > r[-1][0]):
            r.append((int(q[1]), int(q[2]), int(q[3]), float(q[4]), int(q[5]), int(q[6]), float(q[7]), float(q[8])))
        q = re.match(r"MIP:\s+([\d.]+)s nodes\s+\d+ open", l)
        if q and first is None and r: first = float(q[1])
    n = len(re.findall(r"SHRINK presolve end: restart [1-9]", X))
    return r, first, n
print("| 問題 | 最初の根の終わり 秒 既定 → 0.3 | 再スタートした種 | 2 段目の最初の 5 周: 伸び % | 経過秒 | LP の反復 | 行の増え | 伸び ÷ 秒 |\n|---|---|---|---|---|---|---|---|")
for p in P:
    c = {}
    for t in ("def", "h3"):
        Z = []
        for s in (1, 2, 3):
            r, f, n = one(p, s, t); lp0 = RES[p, s, t]["root_lp_value"]
            a = [x for x in r if x[0] <= 25]; b = [x for x in r if 25 < x[0] <= 30]
            if a and b:
                g = 100 * (b[-1][6] - a[-1][6]) / max(1e-9, abs(a[-1][6] - lp0)); w = b[-1][7] - a[-1][7]
                Z.append((g, w, sum(x[4] for x in b), b[-1][5] - a[-1][5], f, n))
            else: Z.append((None,)*4 + (f, n))
        k = lambda i: m([z[i] for z in Z if z[i] is not None])
        c[t] = [k(i) for i in range(5)] + [sum(z[5] > 0 for z in Z)]
    d, h = c["def"], c["h3"]
    print(f"| {p} | {d[4]:.1f} → {h[4]:.1f} | {d[5]} → {h[5]} | {d[0]:.1f} → {h[0]:.1f} | {d[1]:.1f} → {h[1]:.1f} | {d[2]:.0f} → {h[2]:.0f} | {d[3]:.0f} → {h[3]:.0f} | {d[0]/max(d[1],.01):.2f} → {h[0]/max(h[1],.01):.2f} |")
