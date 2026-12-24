"""P58 (既定、1T・120 秒・種 1、ENOMOTO_MIP_POLISH_STATS=v) のログから、磨きの引き金の種類と回数・磨きの秒を問題ごとに数える"""
import gzip, glob, re, os
from collections import Counter
D = os.path.dirname(os.path.abspath(__file__)); T = Counter(); n = 0
for f in sorted(glob.glob(D + "/logs/p58def_*.log.gz")):
    t = gzip.open(f, "rt", errors="replace").read(); n += 1
    e = re.search(r"MIP: root LP -?[\d.e+-]+ \(", t); cut = e.start() if e else len(t)
    N = [(m[1], float(m[2]), float(m[3]), m.start() < cut) for m in re.finditer(r"POLISH_NEED: (estimate|column lower|column upper|row lower|row upper) \d+ amount (\S+) bound \S+ magnitude (\S+)", t)]
    P = [(int(m[1]), float(m[2])) for m in re.finditer(r"POLISH_WARM: \w+.*? (\d+) iters ([\d.]+)s", t)]
    if not N: continue
    tiny = sum(1 for k, a, g, _ in N if k != "estimate" and a <= 1e-14 * max(1, g)); T["引かれた問題"] += 1; T["根の前にも"] += any(x[3] for x in N)
    c = Counter(k.split()[0] for k, *_ in N)
    s = re.search(r'"status": "(\w+)"', t)
    print(f"{os.path.basename(f)[7:-13]:24s} {s and s[1]:11s} 引き金 {len(N):4d} (根の前 {sum(x[3] for x in N)}) {dict(c)} 丸め級 {tiny}  磨き {len(P)} 本 {sum(p[1] for p in P):.3f} 秒 最長 {max([p[1] for p in P] or [0]):.3f}")
print(n, dict(T))
