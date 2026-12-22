#!/usr/bin/env python3
"""段 2 (a): 根のカットのループの止まり方 (CUTSTOP の reason) と、止まった直前 3 ラウンドの伸び。
analysis/treeinc_20261222/logs/arm の既定の腕 (def・c0・h0) のログの、最初の CUTSTOP より前の `MIP: cut round N: ... obj X` を拾う。
伸びは (直前 3 ラウンドの目的値の上がり) ÷ (そのループ全体の上がり) と、÷ (暫定解 − ループの始めの目的値) (暫定解があるとき)。
  python3 cutstop_tail.py → 標準出力 (表)"""
import glob, gzip, json, re, collections
from pathlib import Path
L = Path(__file__).resolve().parents[1] / "treeinc_20261222" / "logs" / "arm"
RND = re.compile(r"^MIP: cut round (\d+): \d+ cuts .* obj (\S+) \(")
rows = []
for f in sorted(glob.glob(str(L / "*_s[123]_*.log.gz"))):
    arm = f.rsplit("_", 1)[1][:-7]
    if arm not in ("def", "c0", "h0"): continue
    objs = []; cs = None
    for l in gzip.open(f, "rt", errors="replace"):
        m = RND.match(l)
        if m: objs.append(float(m[2]))
        if l.startswith("CUTSTOP "): cs = json.loads(l[8:]); break
    if not cs or len(objs) < 2: continue
    s = cs["sense"]; o0 = cs["obj0"]; o1 = objs[-1]
    tot = (o1 - o0) * s
    tail = (o1 - objs[max(0, len(objs) - 4)]) * s
    gap = ((cs["inc"] - o0) * s) if cs.get("inc") is not None else None
    rows.append((cs["reason"], Path(f).name[:-7], len(objs), tail / tot if tot > 0 else 0.0, tail / gap if gap else None))
by = collections.defaultdict(list)
for r in rows: by[r[0]].append(r)
print("| 止まり方 | 本数 | 直前 3 ラウンドの伸び ÷ ループ全体の伸び (中央値・最大) | 同 ÷ (暫定解 − 始めの目的値) (中央値・最大) |")
print("|---|---|---|---|")
med = lambda v: sorted(v)[len(v) // 2] if v else float("nan")
for k, v in sorted(by.items(), key=lambda x: -len(x[1])):
    a = [x[3] for x in v]; b = [x[4] for x in v if x[4] is not None]
    print(f"| {k} | {len(v)} | {med(a):.3f}・{max(a):.3f} | {med(b):.2e}・{max(b) if b else float('nan'):.2e} |")
print()
print("ラウンドの上限で止まった本 (直前 3 ラウンドの伸び ÷ ループ全体が大きい順):")
for r in sorted(by.get("round_limit", []), key=lambda x: -x[3]):
    print(f"  {r[1]}: ラウンド {r[2]}、{r[3]:.3f}、" + (f"{r[4]:.2e}" if r[4] is not None else "暫定解なし"))
