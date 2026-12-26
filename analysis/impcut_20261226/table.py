"""impcut の診断 (diag/<問題>.<腕>.txt) の表。python3 table.py [腕,...]"""
import glob, re, sys, os
D = os.path.dirname(os.path.abspath(__file__)) + "/diag/"
arms = (sys.argv[1] if len(sys.argv) > 1 else "p,l,lu,s,ls,lszd,lszdu").split(",")
P = sorted({os.path.basename(f).split(".")[0] for f in glob.glob(D + "*.txt")})
print("| 問題 | 始め |" + "".join(f" {a} |" for a in arms)); print("|---|---|" + "---|" * len(arms))
for p in P:
    row = []; z0 = None
    for a in arms:
        try: t = open(f"{D}{p}.{a}.txt").read()
        except OSError: row.append("-"); continue
        m = re.search(r"IMPCUT: end arms \S+ obj (\S+) -> (\S+) rows (\d+) .*unsat (\d+) sat (\d+) budget (\d+) sb (\d+) .* all (\S+) ", t)
        e = " **誤り**" if "ERROR" in t or "panick" in t else ""
        if not m: row.append("途中" + e); continue
        z0 = float(m[1]); row.append(f"{float(m[2]) - z0:+.6g} ({m[4]}示/{float(m[8]):.1f}t){e}")
    print(f"| {p} | {z0 if z0 is None else format(z0, '.7g')} | " + " | ".join(row) + " |")
