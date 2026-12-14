"""LOCKFILL (ENOMOTO_MIP_LOCKFILL) の確かめ: リポジトリの根から python analysis/lockfill_20261213/run.py 名前 スレッド 腕... [--tl 秒]
腕: def (既定) / lf (ENOMOTO_MIP_LOCKFILL=1)。種 1。結果は res_名前.jsonl (1 行 1 回、済んだ行は飛ばす)。
- ENOMOTO_MIP_LOG・TRACE_INC・PHASE_INC で、LOCKFILL の行・最初の解の時刻 (MIP-INC)・段の時刻 (MIP-PHASE) を集める。
- 問題の並びは PROBS (この下) の名前から選ぶ。"""
import json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
ROOT = D.parents[1]
PROBS = {
    "chrom": ["chromaticindex512-7", "chromaticindex1024-7"],
    "hard": ["cmflsp50-24-8-8", "germanrr", "neos-3216931-puriri", "neos-4532248-waihi", "satellites2-40", "csched008", "csched007", "irish-electricity"],
}
COMMIT = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--short=9", "HEAD"], capture_output=True, text=True).stdout.strip()
DIRTY = subprocess.run(["git", "-C", str(ROOT), "diff", "--quiet", "HEAD", "--", "src"]).returncode != 0


def one(p, th, arm, tl, out):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_TRACE_INC="1", ENOMOTO_MIP_PHASE_INC="1", ENOMOTO_T_MIP_SEED="1", OPENBLAS_NUM_THREADS="1")
    if arm == "lf":
        env["ENOMOTO_MIP_LOCKFILL"] = "1"
    cmd = [sys.executable, str(ROOT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(ROOT / ".miplib_cache" / f"{p}.mps"), "--time-limit", str(tl), "--threads", str(th)]
    t = time.time()
    try:
        pr = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=tl * 3 + 120)
        res = json.loads(pr.stdout.strip().splitlines()[-1]) if pr.stdout.strip() else {"status": "crash", "rc": pr.returncode}
        err = pr.stderr
    except subprocess.TimeoutExpired as e:
        res, err = {"status": "hang"}, (e.stderr or b"").decode(errors="replace") if isinstance(e.stderr, bytes) else (e.stderr or "")
    incs = [(float(a), float(b)) for a, b in re.findall(r"^MIP-INC (\S+) (\S+)", err, re.M)]
    phases = {a: float(b) for a, b, _ in re.findall(r"^MIP-PHASE (\S+) (\S+) (\S+)", err, re.M)}
    lf = re.findall(r"^MIP: LOCKFILL: .*", err, re.M)
    row = {"problem": p, "threads": th, "arm": arm, "tl": tl, "commit": COMMIT, "src_dirty": DIRTY, "wall": round(time.time() - t, 1),
           **{k: res.get(k) for k in ("status", "objective", "bound", "nodes", "time", "first_solution_time")},
           "incs": incs[:3], "phases": phases, "lockfill": lf[0] if lf else None}
    with open(out, "a") as f:
        f.write(json.dumps(row) + "\n")
    print(p, th, arm, row["status"], row["objective"], row["time"], "first", row["first_solution_time"], (lf[0][15:200] if lf else ""), flush=True)


if __name__ == "__main__":
    a = sys.argv[1:]
    tl = 120
    if "--tl" in a:
        i = a.index("--tl"); tl = int(a[i + 1]); del a[i:i + 2]
    name, th, arms = a[0], int(a[1]), a[2:]
    out = D / f"res_{name}.jsonl"
    done = {(r["problem"], r["threads"], r["arm"]) for r in map(json.loads, open(out))} if out.exists() else set()
    for p in PROBS[name]:
        for arm in arms:
            if (p, th, arm) not in done:
                one(p, th, arm, tl, out)
