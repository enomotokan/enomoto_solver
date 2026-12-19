"""DEPEQ (従属な等式の判定、`ENOMOTO_MIP_DEPDROP=s` の前処理の最後) の手間が大きい問題を探す (analysis/candabl_20261202 5 節):
python scan.py [追加の環境変数=値 ...] → scan.jsonl (問題ごとに 1 行。同じ問題の行があれば飛ばす。出力の名前は環境変数で変わる)。
rel240 の 240 問 (../../rel240_20261202/problems.json) のうち .miplib_cache にあるものを、1 スレッド・種 1・上限 600 秒で、前処理の後
(根の前) で止めて (`ENOMOTO_MIP_DEBUG_PRETIME=stop`) 解き、ログ (`ENOMOTO_MIP_LOG`) の DEPEQ・DEPDROP の行と前処理の秒を残す。"""
import json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[2]
extra = dict(a.split("=", 1) for a in sys.argv[1:])
OUT = D / ("scan" + "".join(f"_{k.replace('ENOMOTO_MIP_', '')}" for k in extra) + ".jsonl")
probs = json.loads((WT / "analysis/rel240_20261202/problems.json").read_text())["all"]
only = os.environ.get("SCAN_ONLY")
if only:
    probs = [p for p in probs if p in only.split(",")]
done = {json.loads(l)["problem"] for l in OUT.read_text().splitlines() if l.strip()} if OUT.exists() else set()
code = "import sys; sys.path.insert(0, %r); import run_miplib_benchmark as rb; from pathlib import Path; from enomoto_solver import benchmark_highs as bh; " \
       "m, _, _, _ = rb._read_our_model_compat(bh, Path(sys.argv[1])); m.solve(None, False, 600.0, None, None, 1)" % str(WT / "scripts")
for p in probs:
    mps = WT / ".miplib_cache" / f"{p}.mps"
    if p in done or not mps.exists():
        continue
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_DEBUG_PRETIME="stop", **extra)
    t0 = time.time()
    try:
        r = subprocess.run([sys.executable, "-c", code, str(mps)], cwd=WT, env=env, capture_output=True, text=True, timeout=900)
        err, rc = r.stderr, r.returncode
    except subprocess.TimeoutExpired as e:
        err, rc = (e.stderr or b"").decode() if isinstance(e.stderr, bytes) else (e.stderr or ""), "timeout"
    dep = [l for l in err.splitlines() if "DEPEQ" in l or "DEPDROP s" in l]
    m = next((re.search(r"equations (\d+) \(nonzeros (\d+)\), independent (\d+), freed in the LP (\d+) \(([\d.]+)s, work (\d+)\)", l) for l in dep if "DEPEQ" in l), None)
    row = {"problem": p, "wall": round(time.time() - t0, 1), "rc": rc, "depeq": dep}
    if m:
        row.update(eq=int(m[1]), nnz=int(m[2]), indep=int(m[3]), freed=int(m[4]), secs=float(m[5]), work=int(m[6]), stopped=any("stopped by" in l for l in dep))
    with open(OUT, "a") as f:
        f.write(json.dumps(row) + "\n")
    print(p, row.get("secs"), row.get("freed"), row.get("stopped"), row["wall"], flush=True)
