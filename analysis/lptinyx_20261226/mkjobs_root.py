"""札を主の根の最初の LP だけに絞った形 (ENOMOTO_LU_TINY_ROOT=1、HR8R 12-26、HEAD5 の依頼) の作業表: python3 mkjobs_root.py <スレッド> <種> <秒> → jobs_root_t<スレッド>_s<種>.json。
problems.json の all (28 問) × 2 腕 (def = 札なし、root = ENOMOTO_LU_TINY_ROOT=1 だけ。LU_TINY_HS・LU_BTRAN_TINY は付けない)。
同じ問題の 2 腕は続けて並べ、先に走らせる腕は問題の番号 + 種の偶奇で入れ替える。既定も同じ版で回し直す (前の def の行とは版が違う)。"""
import json, sys
from pathlib import Path
D = Path(__file__).resolve().parent
th, s, tl = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])
P = json.loads((D / "problems.json").read_text())["all"]
J = []
for i, p in enumerate(P):
    arms = [("def", {}), ("root", {"ENOMOTO_LU_TINY_ROOT": "1"})]
    if (i + s) % 2: arms.reverse()
    J += [[p, "ours", s, tl, f"{a}_t{th}", dict(e, THREADS=th)] for a, e in arms]
(D / f"jobs_root_t{th}_s{s}.json").write_text(json.dumps(J) + "\n"); print(f"jobs_root_t{th}_s{s}.json", len(J))
