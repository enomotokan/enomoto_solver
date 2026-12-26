"""過去のログから、根のカットの第 2 段 (cut loop phase 2) に入った問題と、12-25 の既定化の前後の比べ (removeC) での値を拾う。python3 ph2.py"""
import glob, gzip, json, re, collections
from pathlib import Path
A = Path(__file__).resolve().parents[1]; n = collections.Counter(); h = collections.Counter(); NM = sorted({re.sub(r'\.mps.*$', '', Path(q).name) for q in glob.glob(f"{A.parent}/.miplib_cache/*.mps*")}); big = collections.defaultdict(list)
for f in glob.glob(f"{A}/*2026122[2-6]*/logs*/**/*.log*", recursive=True):
    try: t = (gzip.open(f, "rt", errors="replace") if f.endswith("gz") else open(f, errors="replace")).read()
    except Exception: continue
    if "cut loop done" not in t: continue
    b = Path(f).name; pb = max((q for q in NM if q in b), key=len, default=None)
    if pb is None: continue
    n[pb] += 1; pre = t.split("cut loop done")[0]
    if "cut loop phase 2 (HiGHS" in pre: h[pb] += 1; big[pb].append(max([int(x) for x in re.findall(r"cut round \d+: (\d+) cuts", pre)] or [0]))
print("ログのある問題", len(n), "第 2 段に入った問題", len(h))
for p, c in sorted(h.items(), key=lambda q: -q[1] / n[q[0]]): print(f"{p:32s} {c}/{n[p]} 1 周の最大の本数 (最大) {max(big[p])}")
