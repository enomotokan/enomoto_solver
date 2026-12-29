"""害の確かめの組を作る (README 9.3 節): 既定と NESTHS=nfig。P58 の元・q1・q2 (1T 60 秒・4T 300 秒、種 1) と csched007・csched008・ns1116954 (種 1〜3)。
並べ替えは ../frac_20261226/permute_mps.py の種 1・2 (../acfix_20261226/mk_p58_acd.py と同じ)。q の組は両腕とも REORDER=0。"""
import json, subprocess, sys
from pathlib import Path
H = Path(__file__).resolve().parent; M = H.parents[1]; D = M / ".miplib_cache/perm_p58"; D.mkdir(exist_ok=True)
sys.path.insert(0, str(M / "scripts")); import run_miplib_benchmark as rb
P = json.load(open(H.parent / "lcggain_20261208/p58.json"))
for p in P + ["csched007", "csched008"]:
    src = rb.fetch(p, M / ".miplib_cache")
    for k in (1, 2):
        m = D / f"{p}_q{k}.mps"
        if p in P and not m.exists(): subprocess.run([sys.executable, "-I", str(H.parent / "frac_20261226/permute_mps.py"), str(src), str(m), str(k)], check=True)
A = [["def", {}], ["nfig", {"ENOMOTO_MIP_NESTHS": "nfig"}]]; AQ = [[t, {**e, "ENOMOTO_MIP_REORDER": "0"}] for t, e in A]
W = lambda n, tl, pairs, arms: json.dump({"tl": tl, "pairs": pairs, "arms": arms}, open(H / f"pairs_{n}.json", "w"), indent=1)  # noqa: E731
for th, tl in ((1, 60), (4, 300)):
    W(f"p58_t{th}_x1", tl, [[p, 1, th] for p in P], A)
    W(f"p58_t{th}_q", tl, [[str(D / f"{p}_q{k}.mps"), 1, th] for k in (1, 2) for p in P], AQ)
    W(f"harm3_t{th}", tl, [[p, s, th] for s in (1, 2, 3) for p in ("csched007", "csched008", "ns1116954")], A)
print("問題", len(P))
