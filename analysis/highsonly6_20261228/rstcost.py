# 再スタートの費用の見積もり (estimated、再スタートを決めた・見送った最後の判定) と、再スタート後に測った費用 (measured の最初) を並べる。使い方: python3 rstcost.py
import gzip, re, statistics as st
from pathlib import Path
D = Path(__file__).parent
E = re.compile(r"ROOTRESTART2 .*next stage (\S+)s x shrink (\S+) vs restart cost (\S+)s \((\w+)\)")
Rs = re.compile(r"restart 1 \((\d+) of (\d+) integer")
v = []
for f in sorted((D / "logs").glob("*.log.gz")):
    if "highs" in f.name or "hsol" in f.name: continue
    est = s = None
    for l in gzip.open(f, "rt", errors="replace"):
        if (m := E.search(l)):
            if m[4] == "estimated" and s is None: est = float(m[3])
            elif m[4] == "measured" and s is not None:
                c = float(m[3])
                if est: v.append((c / est, 1 - s)); print(f"{f.name[:-7]:28} 見積もり {est:7.1f} 実測 {c:7.1f} 比 {c/est:.2f} 残る割合 {1-s:.2f}")
                break
        elif (m := Rs.search(l)): s = int(m[1]) / int(m[2])
if v: print(len(v), "走。比の中央値", round(st.median(a for a, _ in v), 2), "残る割合の中央値", round(st.median(b for _, b in v), 2))
