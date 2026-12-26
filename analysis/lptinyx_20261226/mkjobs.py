"""作業表を作る: python3 mkjobs.py <スレッド> <種> <秒> → jobs_t<スレッド>_s<種>.json。
problems.json の all (28 問) × 2 腕 (def = 札なし、tiny = ENOMOTO_LU_TINY_HS=1i・ENOMOTO_LU_BTRAN_TINY=1)。同じ問題の 2 腕は続けて並べ、先に走らせる腕は問題の番号 + 種の偶奇で入れ替える。
回し方 (リポジトリの根から): python3 analysis/lcgol_20261224/run_ab.py <作業表> <結果.jsonl> <先端の作業木> (最大 RSS を max_rss_mb に記録)。"""
import json, sys
from pathlib import Path
D = Path(__file__).resolve().parent
th, s, tl = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])
P = json.loads((D / "problems.json").read_text())["all"]
TINY = {"ENOMOTO_LU_TINY_HS": "1i", "ENOMOTO_LU_BTRAN_TINY": "1"}
J = []
for i, p in enumerate(P):
    arms = [("def", {}), ("tiny", TINY)]
    if (i + s) % 2: arms.reverse()
    J += [[p, "ours", s, tl, f"{a}_t{th}", dict(e, THREADS=th)] for a, e in arms]
(D / f"jobs_t{th}_s{s}.json").write_text(json.dumps(J) + "\n"); print(f"jobs_t{th}_s{s}.json", len(J))
