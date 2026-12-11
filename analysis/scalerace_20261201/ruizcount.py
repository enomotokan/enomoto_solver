"""修正 Ruiz の尺度 (値 r・ri・r1) が根の LP に実際に付ける倍率を数える (親の依頼「一律の尺度の打ち切り方」の 1)。
P の 58 問・neos-1367061・根の LP が重い 6 問を、1 スレッドで前処理の後の最初の尺度の判断まで回し (`ENOMOTO_MIP_ROOTLP_SCALE_COUNT`)、
打ち切り方ごとに 1 でない倍率の行・列の割合、倍率の最大 (log2)、採った回数、ばらつき・係数の幅の前後を書く。
python ruizcount.py 出力.jsonl"""
import json, os, re, subprocess, sys
from pathlib import Path
WT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(WT / "analysis" / "cbcimpl_20261029"))
sys.path.insert(0, str(WT / "scripts"))
from probs import PROBS  # noqa: E402
import run_miplib_benchmark as rb  # noqa: E402
OUT = Path(sys.argv[1])
EXTRA = ["neos-1367061", "ns1644855", "momentum1", "satellites2-40", "satellites2-60-fs", "uccase12", "snp-02-004-104"]
done = {json.loads(l)["problem"] for l in OUT.read_text().splitlines()} if OUT.exists() else set()
for p in list(PROBS) + [q for q in EXTRA if q not in PROBS]:
    if p in done:
        continue
    mps = rb.fetch(p, WT / ".miplib_cache")
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update({"ENOMOTO_MIP_THREADS": "1", "ENOMOTO_T_MIP_SEED": "1", "ENOMOTO_MIP_ROOTLP_SCALE_COUNT": "1"})
    try:
        pr = subprocess.run([str(WT / ".venv/bin/python"), str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "600", "--threads", "1"],
                            env=env, capture_output=True, text=True, timeout=900)
        m = re.search(r"ROOTLP_SCALE_COUNT (\{.*\})", pr.stderr)
        r = json.loads(m.group(1)) if m else {"none": True}
    except subprocess.TimeoutExpired:
        r = {"killed": True}
    with open(OUT, "a") as f:
        f.write(json.dumps({"problem": p, **r}) + "\n")
    print(p, {k: (v if not isinstance(v, dict) else {kk: v[kk] for kk in ("row_frac", "col_frac", "passes")}) for k, v in r.items()}, flush=True)
