"""LCG と木の時間を成果で配る試作 (ENOMOTO_MIP_LCGBANK の e・q、analysis/lcg_20261202 35 節) の比べ: python run.py 問題:秒,... 種,... 設定,...
設定: pi (今の既定)、pie (成果で配る、事前なし)、pieq (成果で配る、成果が溜まるまで q を事前に)。1 スレッド。ログは logs/ (gzip、コミットしない)。
結果は res.jsonl に (同じ (問題, 設定, 種) は飛ばす)。行には LCGBANK の最後の行 (LCG の秒・全体の秒) と、成果の最後の行
(取り分・LCG の成果 (a)・(b)・LCG の秒・木の成果・木の秒) を入れる。"""
import gzip, json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[2]
(D / "logs").mkdir(exist_ok=True)
jobs = [(a, float(c)) for a, c in (x.split(":") for x in sys.argv[1].split(","))]
seeds = [int(s) for s in sys.argv[2].split(",")]
cfgs = sys.argv[3].split(",")
OUT = D / "res.jsonl"
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        r = json.loads(l)
        done.add((r["problem"], r["cfg"], r["seed"]))
commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=WT, capture_output=True, text=True).stdout.strip()
INC = re.compile(r"MIP: new incumbent (\S+) at node \d+ \(([\d.]+)s\)(?: \[(\S+)\])?")
LINE = re.compile(r"LCGBANK: q \S+ .* w ([\d.]+) -> LCG for ([\d.]+)s .*hit (\w+); LCG hits/n (\d+)/(\d+)")
BANK = re.compile(r"LCG ([\d.]+)s of ([\d.]+)s \(([\d.]+)s\)")

for p, tl in jobs:
    for seed in seeds:
        for c in cfgs:
            if (p, c, seed) in done:
                continue
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update(ENOMOTO_MIP_LCGBANK=c, ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED=str(seed), ENOMOTO_MIP_LOG="1")
            log = D / "logs" / f"{p}_{c}_s{seed}.log"
            t0 = time.time()
            with open(log, "w") as f:
                pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"),
                                     "--time-limit", str(int(tl)), "--threads", "1"], cwd=WT, env=env, stdout=subprocess.PIPE, stderr=f, text=True, timeout=tl + 900)
            js = [l for l in pr.stdout.splitlines() if l.startswith("{")]
            res = json.loads(js[-1]) if js else {"status": "crash"}
            res.pop("x", None)
            txt = log.read_text(errors="replace").splitlines()
            inc = [(float(m[2]), float(m[1]), m[3]) for m in map(INC.search, txt) if m]
            ln = [m for m in map(LINE.search, txt) if m]
            fj = [int(ln[-1][4]), int(ln[-1][5]), float(ln[-1][1]), max(float(m[2]) for m in ln)] if ln else None
            bank = [m for m in map(BANK.search, txt) if m]
            ef = [m for m in map(re.compile(r"LCGBANK eff: share (\S+) LCG progress (\S+) \(a (\S+) b (\S+)\) in (\S+)s, tree (\S+) in (\S+)s").search, txt) if m]
            mc = [m for m in map(re.compile(r"MEMCAP: tid 0 limit (\d+) MB peak rss (\d+) MB").search, txt) if m]
            row = {"problem": p, "cfg": c, "seed": seed, "tl": tl, "result": res, "inc": inc, "bank": fj,
                   "lcg_bank": [float(bank[-1][1]), float(bank[-1][3])] if bank else None,
                   "eff": [float(x) for x in ef[-1].groups()] if ef else None, "peak_rss_mb": int(mc[-1][2]) if mc else None, "wall": round(time.time() - t0, 1), "commit": commit}
            with open(OUT, "a") as f:
                f.write(json.dumps(row) + "\n")
            with open(log, "rb") as fi, gzip.open(str(log) + ".gz", "wb") as fo:
                fo.write(fi.read())
            log.unlink()
            print(p, c, seed, res.get("status"), res.get("objective"), res.get("first_solution_time"), res.get("time"), fj, flush=True)
print("ALLDONE", flush=True)
