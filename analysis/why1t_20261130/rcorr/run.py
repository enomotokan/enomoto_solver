"""why1t 11 節 (利用者の問い: 次回の再スタートの見込みと、今までの再スタートの実績に相関はあるか) のデータ取り。
P (58 問、種 1〜3、60 秒) を TREEEFF の g を外して (`ENOMOTO_MIP_TREEEFF=rpsh`、g による打ち切り (前回の得が小さいと次を遅らせる) の偏りを避ける)、
`ENOMOTO_MIP_LOG=1`・`ENOMOTO_MIP_TREE_RESTART_LOG=1` で 1 スレッドと 4 スレッドで回し、ログを残す。
分担 (shards.json) は問題ごと: 同じ (問題, 種) の 1T・4T は同じ機械。ソルバーは同時に 1 つ。
使い方 (リポジトリの根から): python analysis/why1t_20261130/rcorr/run.py K  → res_sK.jsonl、logs/ (gzip、コミットしない。終われば logs_sK.tar.gz に固める)"""
import gzip, json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[2]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
CFGS = {"g0_t1": ("1", {"ENOMOTO_MIP_TREEEFF": "rpsh"}), "g0_t4": ("4", {"ENOMOTO_MIP_TREEEFF": "rpsh"})}
k = int(sys.argv[1])
mine = json.loads((D / "shards.json").read_text())["shards"][k]
OUT = D / f"res_s{k}.jsonl"
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        if l.strip():
            r = json.loads(l); done.add((r["problem"], r["cfg"], r["seed"]))
(D / "logs").mkdir(exist_ok=True)
for p, cfg, seed, tl in mine:
    if (p, cfg, seed) in done:
        continue
    mps = rb.fetch(p, WT / ".miplib_cache")
    th, extra = CFGS[cfg]
    env = {key: v for key, v in os.environ.items() if not key.startswith("ENOMOTO_")}
    env.update({"ENOMOTO_MIP_THREADS": th, "ENOMOTO_T_MIP_SEED": str(seed), "ENOMOTO_MIP_LOG": "1", "ENOMOTO_MIP_TREE_RESTART_LOG": "1", **extra})
    t0 = time.time()
    try:
        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(tl), "--threads", th],
                            cwd=WT, env=env, capture_output=True, text=True, timeout=tl + 300)
        res = [l for l in pr.stdout.splitlines() if l.startswith("{")]
        result = json.loads(res[-1]) if res else {"status": "crash"}
        err = pr.stderr
    except subprocess.TimeoutExpired:
        result, err = {"status": "hang"}, ""
    with gzip.open(D / "logs" / f"{p}_{cfg}_s{seed}.log.gz", "wt") as f:
        f.write(err)
    with open(OUT, "a") as f:
        f.write(json.dumps({"problem": p, "cfg": cfg, "seed": seed, "tl": tl, "result": result, "wall": round(time.time() - t0, 1), "shard": k}) + "\n")
    print(p, cfg, seed, result.get("status"), result.get("time"), flush=True)
