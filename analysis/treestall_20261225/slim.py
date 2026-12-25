"""計測のログ (scratchpad) を、木の記録の行 (ENODE・EBR・TCTRACE の間引き) を除いて logs/ に写す: python3 slim.py <元の logs> <先>"""
import gzip, sys
from pathlib import Path
a, b = Path(sys.argv[1]), Path(sys.argv[2]); b.mkdir(exist_ok=True)
for f in sorted(a.glob("*.log.gz")):
    k = 0
    with gzip.open(f, "rt", errors="replace") as r, gzip.open(b / f.name, "wt") as w:
        for l in r:
            if "ENODE d=" in l or "EBR d=" in l: continue
            if l.startswith("TCTRACE"):
                k += 1
                if k % 5: continue
            w.write(l)
