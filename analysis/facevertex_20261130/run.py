"""試作 ENOMOTO_MIP_FACE_VERTEX の 6 問の比べ (analysis/facevertex_20261130): python run.py [分担 K 分担の数 N] → res[_sK].jsonl に足す (途中から再開できる)。
1 スレッド、600 秒、種 1〜3、ENOMOTO_MIP_LOG=1 (ログは logs/ に gzip、コミットしない。分担の終わりに tar で固めて写す)。
- def = 既定、a = FACE_VERTEX=a (根の最初の LP の後)、b = FACE_VERTEX=b (根のカットのループの終わり)
- 問題は qap10・mushroom-best・pg5_34・fast0507・swath3・30n20b8 (analysis/cut1t_20261129 で頂点の偶然が道筋を分けた問題)"""
import gzip, json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
CFG = {"def": {}, "a": {"ENOMOTO_MIP_FACE_VERTEX": "a"}, "b": {"ENOMOTO_MIP_FACE_VERTEX": "b"}}
PROBS = ["qap10", "mushroom-best", "pg5_34", "fast0507", "swath3", "30n20b8"]
JOBS = [(p, c, s) for s in (1, 2, 3) for p in PROBS for c in CFG]
K, N = (int(sys.argv[1]), int(sys.argv[2])) if len(sys.argv) > 2 else (0, 1)
mine = JOBS[K::N]
OUT = D / (f"res_s{K}.jsonl" if N > 1 else "res.jsonl")
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        if l.strip():
            r = json.loads(l); done.add((r["problem"], r["cfg"], r["seed"]))
TL = 600
(D / "logs").mkdir(exist_ok=True)
for p, c, s in mine:
    if (p, c, s) in done:
        continue
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update({"ENOMOTO_MIP_THREADS": "1", "ENOMOTO_T_MIP_SEED": str(s), "ENOMOTO_MIP_LOG": "1", **CFG[c]})
    t0 = time.time()
    try:
        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"), "--time-limit", str(TL), "--threads", "1"],
                            cwd=WT, env=env, capture_output=True, text=True, timeout=TL + 300)
        res = [l for l in pr.stdout.splitlines() if l.startswith("{")]
        result = json.loads(res[-1]) if res else {"status": "crash"}
        with gzip.open(D / "logs" / f"{p}_{c}_s{s}.log.gz", "wt") as f:
            f.write(pr.stderr)
        result["fv"] = [l for l in pr.stderr.splitlines() if "FACE_VERTEX" in l]
    except subprocess.TimeoutExpired:
        result = {"status": "killed"}
    row = {"problem": p, "cfg": c, "seed": s, "wall": round(time.time() - t0, 1), "result": result}
    with open(OUT, "a") as f:
        f.write(json.dumps(row) + "\n")
    print(p, c, s, result.get("status"), result.get("time"), result.get("nodes"), flush=True)
