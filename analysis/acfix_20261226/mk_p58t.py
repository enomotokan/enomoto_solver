"""P58 で既定と RMB5 の t なしを比べる。元の並びと並べ替え 1 (permute_mps.py)、種 1、300 秒、1T と 4T。
python3 mk_p58t.py 置き場 -> 無ければ並べ替えた mps を作り、jobs_p58t/<1|4>_<番号>.json (2 問ずつ、同じ (問題, 並び) の腕は続けて) を書く"""
import json, subprocess, sys
from pathlib import Path
D = Path(sys.argv[1]); H = Path(__file__).resolve().parent; M = H.parents[1]
sys.path.insert(0, str(M / "scripts"))
P = sorted({j[0] for f in ("jobs_pc_0.json", "jobs_pc_1.json", "jobs_pc_2.json") for j in json.load(open(H / f)) if j[4].startswith("p0def")})
print("問題数", len(P)); (H / "jobs_p58t").mkdir(exist_ok=True)
A = [("pp_def", {}), ("pp_not", {"ENOMOTO_MIP_RMB5": "wbsgcqe"})]
for p in P:
    m = D / f"{p}_q1.mps"
    if not m.exists():
        import run_miplib_benchmark as rb
        subprocess.run([sys.executable, "-I", H.parent / "frac_20261226/permute_mps.py", rb.fetch(p, M / ".miplib_cache"), m, "1"], check=True)
for th in (1, 4):
    for n in range(0, len(P), 2):
        J = []
        for i, p in enumerate(P[n:n + 2]):
            for q, m in enumerate((p, str(D / f"{p}_q1.mps"))):
                for t, e in (A if (n // 2 + i + q) % 2 else A[::-1]): J.append([m, "ours", 1, 300, f"{t}_t{th}", {"THREADS": str(th), **e}])
        json.dump(J, open(H / f"jobs_p58t/{th}_{n // 2:02d}.json", "w"))
