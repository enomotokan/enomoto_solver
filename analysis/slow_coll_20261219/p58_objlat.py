"""P58 の各問で、前処理の後の目的の刻み・範囲 (診断 ENOMOTO_MIP_OBJLAT_DIAG の 1 行、出したら止まる) を既定と ENOMOTO_MIP_OBJRAT=1 で比べる。
同じなら、その問題の道筋は試作で変わらない (根の後の ObjLat の出し直しで変わる余地は残る)。使い方: python p58_objlat.py 出力.jsonl"""
import json, os, subprocess, sys
from pathlib import Path
WT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
P58 = json.loads((WT / "analysis/lcggain_20261208/p58.json").read_text())
out = Path(sys.argv[1])
for p in P58:
    mps = rb.fetch(p, WT / ".miplib_cache")
    row = {"problem": p}
    for arm, extra in (("def", {}), ("objrat", {"ENOMOTO_MIP_OBJRAT": "1"})):
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(extra); env.update({"ENOMOTO_MIP_THREADS": "1", "ENOMOTO_MIP_OBJLAT_DIAG": "1", "OPENBLAS_NUM_THREADS": "1"})
        r = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "120", "--threads", "1"],
                           env=env, capture_output=True, text=True, timeout=600)
        lines = [l for l in r.stderr.splitlines() if l.startswith("OBJLAT_DIAG ")]
        row[arm] = lines[0][len("OBJLAT_DIAG "):] if lines else None
    row["same"] = row["def"] == row["objrat"]
    with open(out, "a") as f:
        f.write(json.dumps(row) + "\n")
    print(p, row["same"], row["objrat"] if not row["same"] else "", flush=True)
