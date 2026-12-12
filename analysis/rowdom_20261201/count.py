"""段階 1: P の 58 問で、試作 `ENOMOTO_MIP_ROWDOM=c` (数えるだけ) の外せる側の数と時間を数える (1 スレッド。対称性の検出の後で止める
`ENOMOTO_MIP_DEBUG_STOP_AFTER_SYM`)。python3 count.py → count.jsonl (問題ごとの ROWDOM の行と前処理の時間)。途中から再開できる"""
import json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts")); sys.path.insert(0, str(WT / "analysis" / "cbcimpl_20261029"))
import run_miplib_benchmark as rb  # noqa: E402
from probs import PROBS  # noqa: E402
OUT = D / "count.jsonl"
done = {json.loads(l)["problem"] for l in OUT.read_text().splitlines() if l.strip()} if OUT.exists() else set()
for p in PROBS:
    if p in done:
        continue
    mps = rb.fetch(p, WT / ".miplib_cache")
    env = dict(os.environ, ENOMOTO_MIP_ROWDOM="c", ENOMOTO_MIP_DEBUG_STOP_AFTER_SYM="1")
    t0 = time.time()
    r = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "120", "--threads", "1"],
                       cwd=WT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, timeout=900)
    m = re.search(r"MIP: ROWDOM: (\d+) dominated sides of (\d+) rows \((\d+) rows dropped, (\d+) ranged rows lose one side\), (\d+) pairs compared \(([\d.]+)s", r.stderr)
    rec = {"problem": p, "wall": round(time.time() - t0, 1)}
    if m:
        rec.update(zip(["sides", "rows", "dropped", "half", "pairs", "secs"], [int(x) for x in m.groups()[:5]] + [float(m.group(6))]))
    else:
        rec["note"] = "ROWDOM の行なし (前処理で解けた・止まったなど)"
    print(json.dumps(rec), flush=True)
    with OUT.open("a") as f:
        f.write(json.dumps(rec) + "\n")
