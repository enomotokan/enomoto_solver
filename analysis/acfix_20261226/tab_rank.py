"""python3 tab_rank.py ログ... : RANKDIAG の行をスレッド・再スタートで足し、成果 (g 伸び・c 閉じた側も数える) ごとに最初の 50 組・200 組・全部の
τ (pc / inf / oth) を出す。w は全部の組の max(0, τ_oth − τ_pc) / (1 − τ_pc)"""
import gzip, json, os, sys
for f in sys.argv[1:]:
    L = [json.loads(l.split("RANKDIAG ", 1)[1]) for l in gzip.open(f, "rt") if "RANKDIAG {" in l]
    o = [os.path.basename(f).replace("_ours.log.gz", ""), f"r {sum(x['r'] * x['nodes'] for x in L) / max(1, sum(x['nodes'] for x in L)):.3f}"]
    for t in "gc":
        for m in range(3):
            v = [x[t][m] for x in L if x[t][m]]
            n = sum(x[0] for x in v)
            if not n: o.append(f"{t}{m} -"); continue
            tau = [sum(x[k] for x in v) / n for k in (1, 2, 3)]
            o.append(f"{t}{m} n{n} " + "/".join(f"{y:+.2f}" for y in tau) + (f" w {max(0, tau[2] - tau[0]) / max(1e-9, 1 - tau[0]):.2f}" if m == 2 else ""))
    print(" | ".join(o))
