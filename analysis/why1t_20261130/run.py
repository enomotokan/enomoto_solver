"""1 スレッドで既定を外すと速くなる理由の調べ (analysis/why1t_20261130): python run.py [分担 K 分担の数 N] → res[_sK].jsonl に足す (途中から再開できる)。
版は cd1bf502f (analysis/cut1t_20261129 の新しい版と同じ src)。1 スレッド、600 秒、種 1〜3、ENOMOTO_MIP_LOG=1 (ログは logs/ に gzip、コミットしない)。
- 外す部品 (analysis/cut1t_20261129/cfg.py と同じ値):
  - R = RESTORE_MAP + HL2_D2 (基底の戻し方 B)
  - T = TREEEFF の g
  - L = LU_REFAC_BAL
- swath3: def・R・T・L・RT・RL・TL・RTL。pg5_34: def・R・L・RL。"""
import gzip, json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
OFF = {"R": {"ENOMOTO_MIP_RESTORE_MAP": "0", "ENOMOTO_MIP_HL2_D2": "0"}, "T": {"ENOMOTO_MIP_TREEEFF": "rpsh"}, "L": {"ENOMOTO_LU_REFAC_BAL": "0"}}
def cfg_env(c):
    env = {}
    if c != "def":
        for k in c:
            env.update(OFF[k])
    return env
PLAN = {"swath3": ["def", "R", "T", "L", "RT", "RL", "TL", "RTL"], "pg5_34": ["def", "R", "L", "RL"]}
JOBS = [(p, c, s) for p, cs in PLAN.items() for s in (1, 2, 3) for c in cs]
K, N = (int(sys.argv[1]), int(sys.argv[2])) if len(sys.argv) > 2 else (0, 1)
mine = JOBS[K::N]
OUT = D / (f"res_s{K}.jsonl" if N > 1 else "res.jsonl")
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        if l.strip():
            r = json.loads(l); done.add((r["problem"], r["cfg"], r["seed"]))
TL = 600
for p, c, s in mine:
    if (p, c, s) in done:
        continue
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update({"ENOMOTO_MIP_THREADS": "1", "ENOMOTO_T_MIP_SEED": str(s), "ENOMOTO_MIP_LOG": "1", **cfg_env(c)})
    t0 = time.time()
    try:
        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"), "--time-limit", str(TL), "--threads", "1"],
                            cwd=WT, env=env, capture_output=True, text=True, timeout=TL + 300)
        res = [l for l in pr.stdout.splitlines() if l.startswith("{")]
        result = json.loads(res[-1]) if res else {"status": "crash"}
        (D / "logs").mkdir(exist_ok=True)
        with gzip.open(D / "logs" / f"{p}_{c}_s{s}.log.gz", "wt") as f:
            f.write(pr.stderr)
    except subprocess.TimeoutExpired:
        result = {"status": "killed"}
    row = {"problem": p, "cfg": c, "seed": s, "wall": round(time.time() - t0, 1), "result": result}
    with open(OUT, "a") as f:
        f.write(json.dumps(row) + "\n")
    print(p, c, s, result.get("status"), result.get("time"), result.get("nodes"), flush=True)
