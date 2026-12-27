"""P58 の既定と t なしの 1T を並べ替え 2 でも (mk_p58t.py の続き。HEAD5、2026-12-27)。種 1、300 秒。
python3 mk_p58t_q2.py 置き場 -> 無ければ並べ替え 2 の mps を作り、jobs_p58t/q2_<番号>.json (4 問ずつ、腕の先後は問題ごとに入れ替え) を書く"""
import json, subprocess, sys
from pathlib import Path
D = Path(sys.argv[1]); H = Path(__file__).resolve().parent; M = H.parents[1]
sys.path.insert(0, str(M / "scripts"))
P = sorted({j[0] for f in ("jobs_pc_0.json", "jobs_pc_1.json", "jobs_pc_2.json") for j in json.load(open(H / f)) if j[4].startswith("p0def")})
A = [("pp_def", {}), ("pp_not", {"ENOMOTO_MIP_RMB5": "wbsgcqe"})]
for p in P:
    m = D / f"{p}_q2.mps"
    if not m.exists():
        import run_miplib_benchmark as rb
        subprocess.run([sys.executable, "-I", H.parent / "frac_20261226/permute_mps.py", rb.fetch(p, M / ".miplib_cache"), m, "2"], check=True)
print("問題数", len(P))
for n in range(0, len(P), 4):
    J = [[str(D / f"{p}_q2.mps"), "ours", 1, 300, f"{t}_t1", {"THREADS": "1", **e}] for i, p in enumerate(P[n:n + 4]) for t, e in (A if i % 2 else A[::-1])]
    json.dump(J, open(H / f"jobs_p58t/q2_{n // 4:02d}.json", "w"))
