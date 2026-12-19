"""試作 ENOMOTO_MIP_HYBRID の小さな前後比べ (README 8 節)。
python run.py [設定...]  (既定は def l s ls lr の全部。HYBRID_OUT=ファイル名 で書き出す先を変える。10 節は HYBRID_OUT=res2.jsonl で def l lr。15 節は HYBRID_OUT=res3.jsonl HYBRID_LOG=1 で def lra lrat (ログつき、最後の HYBRID の行を残す))
- 問題: CP-SAT が勝った 10 問 (analysis/cpsat_20261202)。1 スレッドと 4 スレッド、種 1、60 秒。
- 結果: res.jsonl に 1 行ずつ足す。同じ (問題, 設定, スレッド) の行があれば飛ばす (途中から再開できる)。
- 当方の呼び方は scripts/run_miplib_benchmark.py の --worker-ours。ENOMOTO_ の環境変数は外して、設定の分だけ付ける。"""
import json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
PROBS = "comp07-2idx splice1k1 supportcase6 neos-662469 nursesched-medium-hint03 square47 30n20b8 mzzv11 wachplan cryptanalysiskb128n5obj16".split()
CFG = {"def": {}, "l": {"ENOMOTO_MIP_HYBRID": "l"}, "s": {"ENOMOTO_MIP_HYBRID": "s"}, "ls": {"ENOMOTO_MIP_HYBRID": "ls"}, "lr": {"ENOMOTO_MIP_HYBRID": "lr"}, "lra": {"ENOMOTO_MIP_HYBRID": "lra"}, "lrat": {"ENOMOTO_MIP_HYBRID": "lrat"}}
TL, SEED = 60, 1
cfgs = sys.argv[1:] or list(CFG)
OUT = D / os.environ.get("HYBRID_OUT", "res.jsonl")
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        r = json.loads(l)
        done.add((r["problem"], r["cfg"], r["threads"]))
commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=WT, capture_output=True, text=True).stdout.strip()
for th in (1, 4):
    for p in PROBS:
        for c in cfgs:
            if (p, c, th) in done:
                continue
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update(CFG[c], ENOMOTO_MIP_THREADS=str(th), ENOMOTO_T_MIP_SEED=str(SEED))
            if os.environ.get("HYBRID_LOG"):
                env["ENOMOTO_MIP_LOG"] = "1"
            t0 = time.time()
            pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"),
                                 "--time-limit", str(TL), "--threads", str(th)], cwd=WT, env=env, capture_output=True, text=True, timeout=TL + 600)
            js = [l for l in pr.stdout.splitlines() if l.startswith("{")]
            res = json.loads(js[-1]) if js else {"status": "crash", "err": pr.stderr[-500:]}
            res.pop("x", None)
            row = {"problem": p, "cfg": c, "threads": th, "seed": SEED, "tl": TL, "result": res, "wall": round(time.time() - t0, 1), "commit": commit}
            if os.environ.get("HYBRID_LOG"):
                row["hy"] = [l for l in pr.stderr.splitlines() if l.startswith("MIP: HYBRID")][-4:]
            with open(OUT, "a") as f:
                f.write(json.dumps(row) + "\n")
            print(p, c, th, res.get("status"), res.get("objective"), res.get("bound"), res.get("time"), flush=True)
