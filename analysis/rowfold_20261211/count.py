"""ROWFOLD の数え (解かない): python analysis/rowfold_20261211/count.py 出力.jsonl 問題の一覧.txt [秒]
1T・種 1 で `ENOMOTO_MIP_ROWFOLD=c` (前処理の後・根の LP の前に、行だけの色分けで畳んだ形を出して求解を終える) と
`ENOMOTO_MIP_ROWSYMH=d` (前処理の後の G・G_row の形) を付けて解き、`MIP: ROWFOLD`・`MIP: ROWSYMH presolved` の行を 1 行の JSON に残す。
解くのは本の作業場に入っている版 (pip install -e)。同時に 1 つ。同じ問題の行は飛ばす。"""
import json, os, re, subprocess, sys, time
from pathlib import Path
WT = Path(__file__).resolve().parents[2]
out, lst = sys.argv[1], sys.argv[2]
tl = sys.argv[3] if len(sys.argv) > 3 else "300"
done = set()
if Path(out).exists():
    done = {json.loads(l)["p"] for l in open(out)}
commit = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
KEEP = re.compile(r"MIP: ROWFOLD|MIP: ROWSYMH presolved|MIP: presolve: rows")
for p in [l.strip() for l in open(lst) if l.strip()]:
    if p in done:
        continue
    mps = WT / ".miplib_cache" / f"{p}.mps"
    if not mps.exists():
        print(p, "missing", flush=True)
        continue
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update({"ENOMOTO_MIP_ROWFOLD": "c", "ENOMOTO_MIP_ROWSYMH": "d", "ENOMOTO_T_MIP_SEED": "1", "ENOMOTO_MIP_LOG": "1", "OPENBLAS_NUM_THREADS": "1"})
    t0 = time.time()
    try:
        r = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", tl, "--threads", "1"],
                           cwd=WT, env=env, capture_output=True, text=True, timeout=float(tl) + 300)
        so, se, rc = r.stdout, r.stderr, r.returncode
    except subprocess.TimeoutExpired as e:
        so, se, rc = "", (e.stderr or b"").decode(errors="replace") if isinstance(e.stderr, bytes) else (e.stderr or ""), -9
    try:
        res = json.loads([l for l in so.splitlines() if l.startswith("{")][-1])
    except Exception:
        res = {"status": "crash"}
    keep = [l for l in se.splitlines() if KEEP.search(l)]
    row = {"p": p, "commit": commit, "status": res.get("status"), "rc": rc, "keep": keep, "wall": round(time.time() - t0, 1)}
    if res.get("status") == "crash":
        row["err"] = se[-400:]
    print(p, row["status"], row["wall"], flush=True)
    with open(out, "a") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
