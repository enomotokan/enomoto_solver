"""根の終わりの値の表: python3 tab.py 問題 並びの数 腕 …  (当方は JSON の root_bound、HiGHS は 1 ノードで止めた時の下界。どちらも元の問題の目的値)"""
import gzip, sys, json, re, statistics as st, os
p, n = sys.argv[1], int(sys.argv[2])
for a in sys.argv[3:]:
    V = []; T = []
    for q in range(n):
        f = f"logs/{a}_{p}_q{q}.log.gz"
        if not os.path.exists(f): V.append(None); continue
        t = gzip.open(f, "rt").read()
        if a[0] == "o":
            j = [json.loads(l) for l in t.splitlines() if l.startswith("{")]; V.append(j[-1]["root_bound"] if j else None); T.append(j[-1]["time"] if j else 0)
        else:
            m = re.search(r"HDIAG status (\S+) obj (\S+) bound (\S+) nodes (\S+) time (\S+)", t); V.append(float(m[3]) if m else None); T.append(float(m[5]) if m else 0)
    W = [v for v in V if v is not None]; print(f"{p} {a}: " + " ".join("-" if v is None else f"{v:.6g}" for v in V) + (f"  平均 {st.mean(W):.6g} sd {st.stdev(W):.3g} 秒 {st.mean(T):.0f}" if len(W) > 1 else ""))
