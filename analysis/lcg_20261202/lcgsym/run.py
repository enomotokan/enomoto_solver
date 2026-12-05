"""試作 ENOMOTO_MIP_LCGSYM (analysis/lcg_20261202 31 節) の比べ: python run.py 問題:秒,... 種,... [設定,...]
設定: def (今の既定)、l (LCGSYM=l、π の辞書式の約束、さかのぼって印を付ける形)、lf (約束の葉の形)、ld (約束の二本立て)、i (LCGSYM=i、学んだ節の写し)、
li・lif・lid (約束と写しの両方)。1 スレッド。
ENOMOTO_MIP_LOG つきで解き、ログは logs/ (gzip、コミットしない)。結果は res.jsonl に (同じ (問題, 設定, 種) は飛ばす)。
環境変数 ENOMOTO_MIP_DEBUG_SOL はそのまま渡す (デバッグ解の確かめ)。"""
import gzip, json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[2]
(D / "logs").mkdir(exist_ok=True)
CFG = {"def": {}, "l": {"ENOMOTO_MIP_LCGSYM": "l"}, "i": {"ENOMOTO_MIP_LCGSYM": "i"}, "li": {"ENOMOTO_MIP_LCGSYM": "li"},
       "lf": {"ENOMOTO_MIP_LCGSYM": "lf"}, "lif": {"ENOMOTO_MIP_LCGSYM": "lif"},
       "ld": {"ENOMOTO_MIP_LCGSYM": "ld"}, "lid": {"ENOMOTO_MIP_LCGSYM": "lid"}}
jobs = [(a, float(c)) for a, c in (x.split(":") for x in sys.argv[1].split(","))]
seeds = [int(s) for s in sys.argv[2].split(",")]
cfgs = sys.argv[3].split(",") if len(sys.argv) > 3 else list(CFG)
OUT = D / os.environ.get("LCGSYM_RES", "res.jsonl")  # 計時つきの走りは LCGSYM_RES=res_t.jsonl・LCGSYM_TAG=t で分ける
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        r = json.loads(l)
        done.add((r["problem"], r["cfg"], r["seed"]))
commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=WT, capture_output=True, text=True).stdout.strip()

for p, tl in jobs:
    for seed in seeds:
        for c in cfgs:
            if (p, c, seed) in done:
                continue
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_") or k == "ENOMOTO_MIP_DEBUG_SOL"}
            env.update(CFG[c], ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED=str(seed), ENOMOTO_MIP_LOG="1")
            log = D / "logs" / f"{p}_{c}_s{seed}{os.environ.get('LCGSYM_TAG', '')}.log"
            t0 = time.time()
            with open(log, "w") as f:
                pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"),
                                     "--time-limit", str(int(tl)), "--threads", "1"], cwd=WT, env=env, stdout=subprocess.PIPE, stderr=f, text=True, timeout=tl + 900)
            js = [l for l in pr.stdout.splitlines() if l.startswith("{")]
            res = json.loads(js[-1]) if js else {"status": "crash"}
            res.pop("x", None)
            txt = log.read_text(errors="replace").splitlines()
            lcg = [l for l in txt if l.startswith("MIP: LCG:")]
            sym = [l for l in txt if "MIP: LCGSYM:" in l]
            dbg = [l for l in txt if "MIP_DEBUG_SOL" in l and ("lost" in l or "gone" in l)]
            row = {"problem": p, "cfg": c, "seed": seed, "tl": tl, "result": res, "lcg_n": len(lcg), "lcg_last": lcg[-1:], "sym_first": sym[:1], "sym_last": sym[-1:],
                   "dbg_lost": dbg[:3], "closed": any("MIP: LCG: Closed" in l for l in txt), "wall": round(time.time() - t0, 1), "commit": commit}
            with open(OUT, "a") as f:
                f.write(json.dumps(row) + "\n")
            with open(log, "rb") as fi, gzip.open(str(log) + ".gz", "wb") as fo:
                fo.write(fi.read())
            log.unlink()
            print(p, c, seed, res.get("status"), res.get("objective"), res.get("time"), row["closed"], len(dbg), flush=True)
print("ALLDONE", flush=True)
