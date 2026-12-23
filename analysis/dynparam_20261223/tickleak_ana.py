"""tickleak_run.py のログから、区切りごと (主の求解・サブ MIP) の「CPU ÷ 手間」の表を作る: python3 tickleak_ana.py tickleak_logs/*.log.gz
WCDIAG の行 (`WCDIAG [sub ]<区切り>: cpu C ticks T ratio R | <部分> <生の数> ...`) を問題 × (主/サブ) × 区切りで足し、
比 = ΣCPU / Σ手間 (秒) を出す。1T なのでスレッド CPU ≒ 壁時計。比が 1 より大きいほど、その区切りの仕事が手間に数えられていない。"""
import collections, gzip, re, sys
RX = re.compile(r"WCDIAG (sub )?([^:]+): cpu ([0-9.]+) ticks ([0-9.]+) ratio [0-9.]+ \| ?(.*)")
tab = collections.defaultdict(lambda: [0.0, 0.0, 0])
for f in sys.argv[1:]:
    p = f.split("/")[-1].rsplit("_s", 1)[0]
    for l in gzip.open(f, "rt", errors="replace"):
        m = RX.search(l)
        if not m: continue
        k = (p, "サブ" if m.group(1) else "主", m.group(2)); t = tab[k]
        t[0] += float(m.group(3)); t[1] += float(m.group(4)); t[2] += 1
probs = sorted({k[0] for k in tab})
labels = ["presolve", "root LP and setup", "root cut loop", "root heuristics etc. (until the tree)", "tree (or the rest of the solve)", "before the sub-MIP", "after the sub-MIP (postsolve etc.)"]
print("| 問題 | 主/サブ | " + " | ".join(labels) + " |")
print("|---|---|" + "---|" * len(labels))
for p in probs:
    for side in ("主", "サブ"):
        cells = []
        for lb in labels:
            c, t, n = tab.get((p, side, lb), (0, 0, 0))
            cells.append("-" if n == 0 or c < 0.05 else f"{c / max(t, 1e-9):.2f} ({c:.1f}s/{n})")
        if any(x != "-" for x in cells): print(f"| {p} | {side} | " + " | ".join(cells) + " |")
