"""最適解を渡す走 (当方だけ) の組: python mkjobs2.py <解を置く所>。MIPLIB の解のファイルを取り、proofcmp の sol.py と同じ読み方で値の並びにし、実行可能なら START_FILE と CUTOFF を付けた jobs2.json を書く。"""
import json, sys, urllib.request
from pathlib import Path
D = Path(__file__).resolve().parent; S = Path(sys.argv[1]); (S / "sol").mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(D.parents[0] / "proofcmp_20261222")); import sol
sol.D = S; J = []
for p in ["neos-860300", "neos-4413714-turia", "unitcal_7", "qap10", "swath3", "neos-1456979", "neos-911970", "dano3_3", "fast0507", "nexp-150-20-8-5"]:
    f = S / "sol" / f"{p}.sol.gz"
    if not f.exists():
        f.write_bytes(urllib.request.urlopen(f"https://miplib.zib.de/downloads/solutions/{p}/1/{p}.sol.gz", timeout=60).read())
    x, o, rv, iv, bv = sol.dense(p); print(p, o, rv, iv, bv)
    q = S / f"{p}.txt"; q.write_text("\n".join(map(repr, map(float, x))) + "\n")
    J.append([p, "ours", 1, 300, "opt", {"ENOMOTO_MIP_START_FILE": str(q), "ENOMOTO_MIP_CUTOFF": repr(o + 1e-6 * max(1, abs(o)))}])
json.dump(J, open(D / "jobs2.json", "w"))
