"""親の依頼 (利用者の発案): LCG だけを行き詰まりの兆しで決めた取り分で回す試作 ENOMOTO_MIP_LCGBANK (analysis/lcg_20261202 24 節) の比べ。
設定: def (既定)、p (LCGBANK=p、q = f·d·c)、m (LCGBANK=m、q = f·max(d, c))、pi (LCGBANK=pi、q = p0·f·d·c)。ほかの HYBRID の腕は付けない。
ENOMOTO_MIP_LOG つきで解き、ログを logs/ に、結果と LCGBANK の行の数・最後の行を res.jsonl に (同じ行は飛ばす)。
python run.py 問題:スレッド:秒,... 種,... [設定,...]"""
import json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[2]
(D / "logs").mkdir(exist_ok=True)
CFG = {"def": {}, "p": {"ENOMOTO_MIP_LCGBANK": "p"}, "m": {"ENOMOTO_MIP_LCGBANK": "m"}, "pi": {"ENOMOTO_MIP_LCGBANK": "pi"}}
jobs = [(a, int(b), float(c)) for a, b, c in (x.split(":") for x in sys.argv[1].split(","))]
seeds = [int(s) for s in sys.argv[2].split(",")]
cfgs = sys.argv[3].split(",") if len(sys.argv) > 3 else list(CFG)
OUT = D / "res.jsonl"
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        r = json.loads(l)
        done.add((r["problem"], r["cfg"], r["threads"], r["seed"]))
commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=WT, capture_output=True, text=True).stdout.strip()
for p, th, tl in jobs:
    for seed in seeds:
        for c in cfgs:
            if (p, c, th, seed) in done:
                continue
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update(CFG[c], ENOMOTO_MIP_THREADS=str(th), ENOMOTO_T_MIP_SEED=str(seed), ENOMOTO_MIP_LOG="1")
            log = D / "logs" / f"{p}_{c}_T{th}_s{seed}.log"
            t0 = time.time()
            with open(log, "w") as f:
                pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"),
                                     "--time-limit", str(int(tl)), "--threads", str(th)], cwd=WT, env=env, stdout=subprocess.PIPE, stderr=f, text=True, timeout=tl + 900)
            js = [l for l in pr.stdout.splitlines() if l.startswith("{")]
            res = json.loads(js[-1]) if js else {"status": "crash"}
            res.pop("x", None)
            txt = log.read_text(errors="replace").splitlines()
            bank = [l for l in txt if "MIP: LCGBANK:" in l]
            fin = [l for l in txt if "LCGGAP metrics final" in l or "LCGBANK leaves" in l]
            row = {"problem": p, "cfg": c, "threads": th, "seed": seed, "tl": tl, "result": res, "bank_n": len(bank), "bank_last": bank[-1:], "bank_first": bank[:1],
                   "final": fin[-2:], "closed": any("MIP: LCG: Closed" in l for l in txt), "wall": round(time.time() - t0, 1), "commit": commit}
            with open(OUT, "a") as f:
                f.write(json.dumps(row) + "\n")
            print(p, c, th, seed, res.get("status"), res.get("objective"), res.get("time"), len(bank), bank[-1:], flush=True)
print("ALLDONE", flush=True)
