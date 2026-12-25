"""rmb5t の作業表: python3 mkjobs.py <スレッド数> <種,...> <秒> [問題 ...] > 作業表.json (問題を省くと P58)。
def = 既定 (RMB5=wtbsgcqe)、not = `t` だけ抜く (RMB5=wbsgcqe)。同じ (問題, 種) の 2 腕を続けて並べ、先の腕は問題の番号 + 種の偶奇で入れ替える。"""
import json, sys
from pathlib import Path
R = Path(__file__).resolve().parents[2]
th, seeds, tl = int(sys.argv[1]), [int(s) for s in sys.argv[2].split(",")], int(sys.argv[3])
P = [l.split()[0] for l in (R / "analysis/rowsymh_20261210/p58.txt").read_text().splitlines() if l.strip() and not l.startswith("#")]
assert len(P) == 58
J, sfx = [], f"_t{th}_{tl}"
for s in seeds:
    for i, p in enumerate(P):
        if sys.argv[4:] and p not in sys.argv[4:]: continue
        A = [("def" + sfx, {"THREADS": th}), ("not" + sfx, {"THREADS": th, "ENOMOTO_MIP_RMB5": "wbsgcqe"})]
        J += [[p, "ours", s, tl, t, e] for t, e in (A if (i + s) % 2 == 0 else A[::-1])]
print(json.dumps(J))
