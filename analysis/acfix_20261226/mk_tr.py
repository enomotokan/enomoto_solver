"""再スタート後の根の下界が下がる 7 問で、既定と根の終わりのカットも持ち込む形 (`RESTART_ROOT_CUTS=r`) を比べる
(HEAD5 の指示で 2 腕・300 秒。`r` の平均が 0.97 以下のときだけ、木からの再スタートを切る腕 `TREE_RESTART=0` を足す)。
元の並びと並べ替え 1、種 1、300 秒、1T。python3 mk_tr.py 置き場 -> jobs_tr/<問題の番号>_<並び>.json (同じ (問題, 並び) の腕は続けて、順は回す)"""
import json, subprocess, sys
from pathlib import Path
D = Path(sys.argv[1]); H = Path(__file__).resolve().parent; M = H.parents[1]
sys.path.insert(0, str(M / "scripts")); import run_miplib_benchmark as rb  # noqa: E402
P = ["mas74", "mas76", "ran14x18-disj-8", "swath3", "supportcase26", "timtab1", "neos-4738912-atrato"]
A = [("tr_def", {}), ("tr_rc", {"ENOMOTO_MIP_RESTART_ROOT_CUTS": "r"})]
(H / "jobs_tr").mkdir(exist_ok=True)
for i, p in enumerate(P):
    src = rb.fetch(p, M / ".miplib_cache"); m = D / f"{p}_q1.mps"
    if not m.exists(): subprocess.run([sys.executable, "-I", H.parent / "frac_20261226/permute_mps.py", src, m, "1"], check=True)
    for q, f in enumerate((p, str(m))):
        k = (i + q) % 2
        json.dump([[f, "ours", 1, 300, f"{t}_t1", {"THREADS": "1", **e}] for t, e in A[k:] + A[:k]], open(H / f"jobs_tr/{i}_{q}.json", "w"))
