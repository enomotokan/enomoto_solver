"""supportcase33 の 1T 退化の調べの回し役。
問題は REGR_PROB (既定 supportcase33)、時間は REGR_TL (既定 600 秒) で変える。
使い方: python run.py <出力.jsonl> <組の json> 。組の json は [[ラベル, 作業木, {環境変数}, 種], ...]。
各組を 1T・600 秒で解き、結果の辞書・暫定解の履歴 (MIP-INC)・ログの要点を 1 行ずつ足す。済んだ (ラベル, 種) は飛ばす。
ログ全体 (ENOMOTO_MIP_LOG=1) は LOGDIR に置く (コミットしない)。"""
import json, os, subprocess, sys, time
from pathlib import Path

D = Path(__file__).resolve().parent
MPS = D.parents[1] / ".miplib_cache" / (os.environ.get("REGR_PROB", "supportcase33") + ".mps")
LOGDIR = Path(os.environ.get("REGR_LOGDIR", "/tmp/claude-0/s/614882342025/scratchpad/regr_logs"))
LOGDIR.mkdir(parents=True, exist_ok=True)
TL = float(os.environ.get("REGR_TL", "600"))
out = Path(sys.argv[1])
jobs = json.loads(Path(sys.argv[2]).read_text())
done = set()
if out.exists():
    for l in out.read_text().splitlines():
        r = json.loads(l)
        if r["result"].get("status") not in ("crash", "killed"):
            done.add((r["label"], r["seed"]))
for label, wt, extra, seed in jobs:
    if (label, seed) in done:
        continue
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_") and k != "PYTHONPATH"}
    env.update({"PYTHONPATH": str(Path(wt) / "python"), "ENOMOTO_MIP_THREADS": "1", "ENOMOTO_T_MIP_SEED": str(seed),
                "ENOMOTO_MIP_TRACE_INC": "1", "OPENBLAS_NUM_THREADS": "1", "ENOMOTO_MIP_LOG": "1"})
    env.update(extra)
    lp = LOGDIR / f"{label}_s{seed}.err"
    t0 = time.time()
    with open(lp, "w") as ef:
        pr = subprocess.run([sys.executable, str(D / "worker.py"), str(MPS), str(TL), "1"], cwd="/", env=env,
                            stdout=subprocess.PIPE, stderr=ef, text=True, timeout=TL + 300)
    try:
        res = json.loads([l for l in pr.stdout.splitlines() if l.startswith("{")][-1])
    except Exception:  # noqa: BLE001
        res = {"status": "crash", "returncode": pr.returncode}
    tr = [[float(a), float(b)] for _, a, b in (l.split() for l in open(lp) if l.startswith("MIP-INC ") and len(l.split()) == 3)]
    res["trace"] = tr
    commit = subprocess.run(["git", "-C", wt, "rev-parse", "--short=9", "HEAD"], capture_output=True, text=True).stdout.strip()
    with open(out, "a") as f:
        f.write(json.dumps({"label": label, "seed": seed, "commit": commit, "env": extra, "tl": TL, "result": res,
                            "wall": round(time.time() - t0, 1), "log": str(lp), "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
    print(label, seed, res.get("status"), res.get("objective"), res.get("best_bound"), res.get("nodes"), round(res.get("time", 0), 1), flush=True)
