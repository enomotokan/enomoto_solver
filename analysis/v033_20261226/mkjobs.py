"""vsold の作業表を作る: python3 mkjobs.py <スレッド数> <種,...> → jobs_t<スレッド>_s<種>.json (種ごとに 1 つ)。
P58 (analysis/rowsymh_20261210/p58.txt) × 2 腕 (A = fa02a539c6 (0.3.3)、B = 835b6167d0 (先端))、300 秒。同じ (問題, 種) の 2 腕は続けて並べ、
先に走らせる腕は問題の番号 + 種の偶奇で入れ替える。腕の作業木は run.py の WT で決まる (作業表には札だけを書く)。"""
import json, sys
from pathlib import Path
D = Path(__file__).resolve().parent; ROOT = D.parents[1]
th = int(sys.argv[1]); seeds = [int(s) for s in sys.argv[2].split(",")]
P58 = [l.split()[0] for l in (ROOT / "analysis/rowsymh_20261210/p58.txt").read_text().splitlines() if l.strip() and not l.startswith("#")]
assert len(P58) == 58
for s in seeds:
    J = []
    for i, p in enumerate(P58):
        arms = ["A", "B"] if (i + s) % 2 == 0 else ["B", "A"]
        J += [[p, "ours", s, 300, a, {"THREADS": th}] for a in arms]
    (D / f"jobs_t{th}_s{s}.json").write_text(json.dumps(J) + "\n"); print(f"jobs_t{th}_s{s}.json", len(J))
