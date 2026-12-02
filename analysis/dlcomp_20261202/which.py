"""影響を受ける問題の見分け: 成分分解 (COMPSPLIT) で 2 つ以上の成分に分かれる問題を数える。python which.py [スレッド (既定 4)] [分担 i/k] → which.jsonl。
分担 i/k なら 240 問の i 番目から k 個おきだけを見る (1 スレッドで k 本並べて回す用。分かれるかは前処理の後の問題で決まり、前処理はスレッド数によらない)。
`ENOMOTO_MIP_COMPSPLIT=d` (分けたことを 1 行出す。ほかの動きは既定と同じ) で解き始め、`COMPSPLIT:` の行が出たら止める。
出なければ、対称性の検出の後で止める (`ENOMOTO_MIP_DEBUG_STOP_AFTER_SYM`。分けた問題では検出の前に成分を解き始めるので、その前に行が出る)。
問題は analysis/combo2_20261125/s2/problems.json の 240 問。上限 300 秒 (前処理が終わらなければ unknown)。"""
import json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
th = sys.argv[1] if len(sys.argv) > 1 else "4"
probs = json.loads((WT / "analysis/combo2_20261125/s2/problems.json").read_text())
probs = probs["all"]
if len(sys.argv) > 2:
    i, k = map(int, sys.argv[2].split("/"))
    probs = probs[i::k]
OUT = D / "which.jsonl"
done = {json.loads(l)["problem"] for l in OUT.read_text().splitlines() if l.strip()} if OUT.exists() else set()
for p in probs:
    if p in done:
        continue
    mps = rb.fetch(p, WT / ".miplib_cache")
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENOMOTO_MIP_THREADS=th, ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_COMPSPLIT="d", ENOMOTO_MIP_DEBUG_STOP_AFTER_SYM="1")
    t0 = time.time()
    pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "300", "--threads", th],
                          cwd=WT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    line = None
    for l in pr.stderr:
        if l.startswith("COMPSPLIT:"):
            line = l.strip()
            break
    pr.kill(); pr.wait()
    row = {"problem": p, "threads": int(th), "split": line is not None, "line": line, "secs": round(time.time() - t0, 1)}
    with open(OUT, "a") as f:
        f.write(json.dumps(row) + "\n")
    print(p, row["split"], line or "", row["secs"], flush=True)
