"""木の分離がカットを加えない理由の数え (analysis/nodesep_20261222/README.md)。

使い方: python3 run.py out.jsonl 問題[:腕],... 種 秒
- 腕: def (既定) / cap<N> (ENOMOTO_T_MIP_NODE_ROWS_MIN=N)。
- proofcmp (analysis/proofcmp_20261222) と同じく、打ち切り値 ENOMOTO_MIP_CUTOFF = 最適値 + 1e-6·max(1, |最適値|) を与える (開始解は与えない)。
- 1T、ENOMOTO_MIP_LOG=1。NODESEP・node diag の行を行に入れ、ログ全体を logs/ に gz で残す。
"""
import gzip, json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
OUT = Path(sys.argv[1]); ITEMS = sys.argv[2].split(","); SEED = int(sys.argv[3]); TL = int(sys.argv[4])
OPT = {r["problem"]: r["opt"] for r in json.load(open(WT / "analysis/proofcmp_20261222/probs.json"))}
(D / "logs").mkdir(exist_ok=True)
commit = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=10", "HEAD"], capture_output=True, text=True).stdout.strip()
done = {(r["problem"], r["arm"], r["seed"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()


def find(p):
    c = WT / ".miplib_cache"
    return c / f"{p}.mps" if (c / f"{p}.mps").exists() else rb.fetch(p, c)


for it in ITEMS:
    p, arm = (it.split(":") + ["def"])[:2]
    if (p, arm, SEED) in done:
        continue
    o = OPT[p]
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(PYTHONPATH=str(WT / "python"), OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED=str(SEED),
               ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_CUTOFF=repr(o + 1e-6 * max(1.0, abs(o))))
    if arm.startswith("cap"):
        env["ENOMOTO_T_MIP_NODE_ROWS_MIN"] = arm[3:]
    pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(find(p)),
                         "--time-limit", str(TL), "--threads", "1"], cwd="/", env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    js = [l for l in pr.stdout.splitlines() if l.startswith("{")]
    res = json.loads(js[-1]) if js else {"status": "crash", "returncode": pr.returncode, "err": pr.stderr[-400:]}
    res.pop("x", None); res.pop("trace", None)
    keep = [l for l in pr.stderr.splitlines() if l.startswith(("MIP: NODESEP", "MIP: node diag:", "MIP: adaptive node cuts"))]
    rec = {"problem": p, "arm": arm, "seed": SEED, "tl": TL, "commit": commit, "result": res, "diag": keep}
    with gzip.open(D / "logs" / f"{p}_{arm}_s{SEED}.log.gz", "wt") as f:
        f.write(pr.stderr)
    with open(OUT, "a") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(p, arm, SEED, res.get("status"), res.get("time"), res.get("nodes"), *keep, sep="\n  ", flush=True)
print("ALLDONE")
