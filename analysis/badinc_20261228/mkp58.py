"""P58 の害の確かめ (1T・60 秒・種 1、腕 def・A1・…)。並びは ×1 と並べ替え q1・q2 (frac_20261226/permute_mps.py)。
python3 mkp58.py 腕,… → 足りない問題を取り、並べ替えを .miplib_cache/perm/ に置き、jobs_p58_<並び>_<列>.json (3 列) を書く。
同じ (問題, 並び) の腕は同じ列で続けて流し、順は 1 組ごとに入れ替える。計測中は回さない (取り込みと並べ替えで台を使う)"""
import json, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]; C = MAIN / ".miplib_cache"; P = C / "perm"; P.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(MAIN / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
arms = ["def"] + sys.argv[1].split(","); probs = json.load(open(MAIN / "analysis/lcggain_20261208/p58.json"))
for q in ("x1", "q1", "q2"):
    cols = [[], [], []]
    for i, p in enumerate(probs):
        src = rb.fetch(p, C); path = p
        if q != "x1":
            dst = P / f"{p}_{q}.mps"
            if not dst.exists(): subprocess.run([sys.executable, "-I", str(MAIN / "analysis/frac_20261226/permute_mps.py"), str(src), str(dst), q[1]], check=True)
            path = str(dst)
        k = i % len(arms)
        for a in arms[k:] + arms[:k]:
            cols[i % 3].append([path, "ours", 1, 60.0, f"p58{a}_{q}", {} if a == "def" else {"ENOMOTO_MIP_BADINC": a}])
    for i, c in enumerate(cols): json.dump(c, open(D / f"jobs_p58_{q}_{i}.json", "w"))
