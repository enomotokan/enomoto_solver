"""logs/*.log.gz から dano3_5 の要の数を抜き出して並べる (根の LP・カットのループ・根の発見法・木の初め・終わりの行)。
python3 summ.py [ログ ...] (既定は logs/ の全部)"""
import gzip, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent
fs = [Path(p) for p in sys.argv[1:]] or sorted((D / "logs").glob("*.log.gz"))
pats = [("rootlp", r"^MIP: root LP 5"), ("cutloop", r"^MIP: cut loop done"), ("probe", r"^MIP: cut selection probe \(")
        , ("afterheur", r"^MIP: after root heuristics"), ("trstart", r"^TRSTAT: tree start"), ("branching", r"^MIP: branching:")]
for f in fs:
    L = gzip.open(f, "rt").read().splitlines()
    print("==", f.name)
    for k, p in pats:
        for l in L:
            if re.search(p, l): print(f"  {k:10s}", l[:230]); break
    prog = [l for l in L if re.match(r"^MIP:\s+[\d.]+s nodes", l)]
    if prog: print("  lastprog  ", prog[-1][:260])
    nc = sum(1 for l in L if re.match(r"^MIP: cut round \d+: \d+ cuts", l))
    print("  cutrounds ", nc, " inc", [l.split()[1:3] for l in L if l.startswith("MIP-INC")][-3:])
