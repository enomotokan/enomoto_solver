"""LCGFORM の数え (analysis/lcgform_20261229)。1 問ずつ直列に解き、標準エラーの `LEAFROW:`・`LCGTHREAD:` の行と結果を OUT に 1 行ずつ書く (同じ組は飛ばす)。
使い方: python3 analysis/lcgform_20261229/run.py 問題:スレッド:秒:種:腕 [...]
腕: base = 診断を入れる前の版 (環境変数 BASE にその版の PYTHONPATH)、off = この版 (札なし)、cuts = 根のカットの影、mtz・psplit・flowsplit = その試作のカットも入れた影。
問題は miplib.zib.de から CACHE (既定は一時の置き場) に 1 問ずつ取る。"""
import json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
OUT = D / os.environ.get("OUT", "res.jsonl")
CACHE = Path(os.environ.get("CACHE", "/tmp/claude-0/mps"))
LOG = Path(os.environ["LOGDIR"]) if "LOGDIR" in os.environ else None
C = {"ENOMOTO_MIP_DEBUG_LEAFROW": "1", "ENOMOTO_MIP_DEBUG_LEAFROW_CUTS": "1"}
ARMS = {"base": {}, "off": {}, "cuts": C, "mtz": {**C, "ENOMOTO_MIP_MTZ": "s"}, "psplit": {**C, "ENOMOTO_MIP_PSPLIT": "n", "ENOMOTO_MIP_PSPLIT_AT": "fe", "ENOMOTO_T_MIP_PSPLIT_WORK": "5"}, "flowsplit": {**C, "ENOMOTO_MIP_FLOWSPLIT": "1"}, "balcut": {**C, "ENOMOTO_MIP_BALCUT": "1"}}
done = {tuple(json.loads(l)["key"]) for l in OUT.read_text().splitlines()} if OUT.exists() else set()
commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=WT, capture_output=True, text=True).stdout.strip()
for a in sys.argv[1:]:
    p, th, tl, seed, arm = a.split(":")
    key = (p, int(th), float(tl), int(seed), arm)
    if key in done:
        continue
    try:
        mps = rb.fetch(p, CACHE)
    except Exception as e:  # noqa: BLE001
        print(p, "取れない:", e, flush=True)
        continue
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ARMS[arm], ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED=seed, OPENBLAS_NUM_THREADS="1", PYTHONPATH=os.environ["BASE"] if arm == "base" else str(WT / "python"))
    cmd = [sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", tl, "--threads", th]
    t0 = time.time()
    try:
        q = subprocess.run(cmd, cwd=WT, env=env, capture_output=True, text=True, timeout=float(tl) * 2 + 300)
        out, err, rc = q.stdout, q.stderr, q.returncode
    except subprocess.TimeoutExpired as e:
        out, err, rc = "", (e.stderr or b"").decode("utf-8", "replace"), "timeout"
    if LOG:
        LOG.mkdir(parents=True, exist_ok=True)
        (LOG / f"{p}_t{th}_s{seed}_{arm}.log").write_text(err)
    res = json.loads(out.strip().splitlines()[-1]) if out.strip() else {}
    res.pop("x", None)
    g = lambda tag: [json.loads(m) for m in re.findall(tag + r": (\{.*\})", err)]  # noqa: E731
    row = {"key": key, "commit": commit, "rc": rc, "wall": round(time.time() - t0, 1), "res": {k: res.get(k) for k in ("status", "objective", "bound", "nodes", "time")}, "leafrow": g("LEAFROW"), "lcgthread": g("LCGTHREAD"), "cutrow": g("CUTROW")}
    with open(OUT, "a") as f:
        f.write(json.dumps(row) + "\n")
    print(key, row["wall"], row["res"], "rows", len(row["leafrow"]), flush=True)
