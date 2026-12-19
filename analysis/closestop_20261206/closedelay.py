"""閉じてから探索を終えるまでの遅れ: python closedelay.py。各ログで、LCG の Closed の後の LCGBANK の行の時刻 (LCG を始めた時刻) + その回の LCG の秒 = 閉じた時刻、
探索を終えた時刻 (CLOSESTOP・WAITPRUNE の行、なければ finish start) との差を出す。時刻はどれも Solver の時計。"""
import re
from pathlib import Path
D = Path(__file__).resolve().parent
for f in sorted((D / "logs").glob("chromaticindex*.log")):
    t = f.read_text().splitlines()
    close = end = None
    for i, l in enumerate(t):
        if "MIP: LCG: Closed" in l and close is None:
            for l2 in t[i + 1:i + 4]:
                m = re.search(r"LCG for ([0-9.]+)s .*\(([0-9.]+)s\)$", l2)
                if m:
                    close = float(m.group(2)) + float(m.group(1))
                    break
        if close is not None and end is None:
            m = re.search(r"(CLOSESTOP: the tree|WAITPRUNE|finish start).*\(([0-9.]+)s\)$", l)
            if m:
                end = float(m.group(2))
    nodes = re.findall(r"solve returned \w+ after ([0-9.]+)s", "\n".join(t))
    print(f"{f.stem:45s} 閉じた {close if close is None else round(close, 2)} 終えた {end} 遅れ {None if close is None or end is None else round(end - close, 2)} 返した {nodes[-1] if nodes else '-'}")
