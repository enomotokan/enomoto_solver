"""FMELIM: 240 問で、試作 `ENOMOTO_MIP_FMELIM` が消す列を数え、根の LP の大きさと根の LP までの秒を既定と比べる。
使い方: python scan.py <腕> [問題 ...]   腕は fm (ENOMOTO_MIP_FMELIM=1) か def。問題を省けば combo3_20261126/s2/problems.json の 240 問。
- 1 スレッド・種 1・ENOMOTO_MIP_LOG=1 で根の LP を解く直前まで回し ("MIP: root LP size" の行で止める)、行・固定でない列・非零と
  そこまでの秒を取る (presize240 の measure.py と同じ)。fm の腕は診断 ENOMOTO_DEBUG_FMELIM の行 (消した列・行・非零) も取る。
- 上限 300 秒 (根の LP まで来なければ、その秒と最後の行だけ残す)。
出力: scan_<腕>.jsonl に 1 問 1 行 (済んだ問題は飛ばす)。"""
import json, os, re, subprocess, sys, time, threading
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
TL = 300
arm = sys.argv[1]
assert arm in ("fm", "def")
OUT = D / f"scan_{arm}.jsonl"
probs = sys.argv[2:] or json.load(open(WT / "analysis/combo3_20261126/s2/problems.json"))["all"]
done = {json.loads(l)["problem"] for l in open(OUT)} if OUT.exists() else set()


def ours(mps):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1")
    if arm == "fm":
        env.update(ENOMOTO_MIP_FMELIM="1", ENOMOTO_DEBUG_FMELIM="1")
    t0 = time.time()
    r = {"fm": []}
    pr = subprocess.Popen([sys.executable, "-u", str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", "1"],
                          cwd=WT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
    killer = threading.Timer(TL + 30, pr.kill)
    killer.start()
    last = ""
    for line in pr.stdout:
        last = line.strip()[:300]
        m = re.match(r"FMELIM: columns (\d+) rows removed (\d+) added (\d+) nonzeros (\d+) -> (\d+)", line)
        if m:
            r["fm"].append([int(g) for g in m.groups()])
        if "panicked" in line or "Traceback" in line:
            r.setdefault("err", []).append(line.strip()[:300])
        m = re.match(r"MIP: root LP size: rows (\d+), free columns (\d+), nonzeros (\d+)", line)
        if m:
            r.update(rows=int(m.group(1)), cols=int(m.group(2)), nnz=int(m.group(3)), t=round(time.time() - t0, 2))
            pr.kill()
            break
        if line.startswith("{"):
            try:
                r["final"] = json.loads(line)
            except ValueError:
                pass
    killer.cancel()
    pr.kill()
    pr.wait()
    if "rows" not in r:
        r["t"] = round(time.time() - t0, 2)
        r["last"] = last
    return r


for p in probs:
    if p in done:
        continue
    try:
        mps = rb.fetch(p, WT / ".miplib_cache")
    except Exception as e:
        with open(OUT, "a") as f:
            f.write(json.dumps({"problem": p, "error": str(e)[:200]}) + "\n")
        continue
    rec = {"problem": p, **ours(mps)}
    with open(OUT, "a") as f:
        f.write(json.dumps(rec) + "\n")
    print(p, rec.get("fm"), rec.get("rows"), rec.get("cols"), rec.get("nnz"), rec.get("t"), flush=True)
