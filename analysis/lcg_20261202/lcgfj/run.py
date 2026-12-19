"""試作 ENOMOTO_MIP_LCGFJ (analysis/lcg_20261202 32 節) の比べ: python run.py 問題:秒,... 種,... [設定,...]
設定: def (今の既定)、b (LCGFJ=b、全体の LCG の決定で 0-1 列を先に選ぶだけ)、f (LCGFJ=f、それに加えて 0-1 列を決め切った点で FJ・Local-MIP で残りを探す)。
1 スレッド。ENOMOTO_MIP_LOG つきで解き、ログは logs/ (gzip、コミットしない)。結果は res.jsonl に (同じ (問題, 設定, 種) は飛ばす)。
行には、暫定解の記録 (ログの "new incumbent" の (秒, 値, 出どころ))、LCGFJ の行の合計 (決め切った点・探した数・解・探した秒)、
LCGBANK の最後の行の LCG の秒を入れる。"""
import gzip, json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[2]
(D / "logs").mkdir(exist_ok=True)
CFG = {"def": {}, "b": {"ENOMOTO_MIP_LCGFJ": "b"}, "f": {"ENOMOTO_MIP_LCGFJ": "f"}}
jobs = [(a, float(c)) for a, c in (x.split(":") for x in sys.argv[1].split(","))]
seeds = [int(s) for s in sys.argv[2].split(",")]
cfgs = sys.argv[3].split(",") if len(sys.argv) > 3 else list(CFG)
OUT = D / "res.jsonl"
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        r = json.loads(l)
        done.add((r["problem"], r["cfg"], r["seed"]))
commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=WT, capture_output=True, text=True).stdout.strip()
INC = re.compile(r"MIP: new incumbent (\S+) at node \d+ \(([\d.]+)s\)(?: \[(\S+)\])?")
FJ = re.compile(r"MIP: LCGFJ: 0-1 complete points (\d+) searches (\d+) solutions (\d+) search ([\d.]+)s, LCG ([\d.]+)s")
BANK = re.compile(r"LCG ([\d.]+)s of ([\d.]+)s \(([\d.]+)s\)")

for p, tl in jobs:
    for seed in seeds:
        for c in cfgs:
            if (p, c, seed) in done:
                continue
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update(CFG[c], ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED=str(seed), ENOMOTO_MIP_LOG="1")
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
            fj = [0, 0, 0, 0.0, 0.0]
            for m in map(FJ.search, txt):
                if m:
                    fj = [fj[0] + int(m[1]), fj[1] + int(m[2]), fj[2] + int(m[3]), fj[3] + float(m[4]), fj[4] + float(m[5])]
            bank = [m for m in map(BANK.search, txt) if m]
            row = {"problem": p, "cfg": c, "seed": seed, "tl": tl, "result": res, "inc": inc, "fj": fj,
                   "lcg_bank": [float(bank[-1][1]), float(bank[-1][3])] if bank else None,
                   "wall": round(time.time() - t0, 1), "commit": commit}
            with open(OUT, "a") as f:
                f.write(json.dumps(row) + "\n")
            with open(log, "rb") as fi, gzip.open(str(log) + ".gz", "wb") as fo:
                fo.write(fi.read())
            log.unlink()
            print(p, c, seed, res.get("status"), res.get("objective"), res.get("first_solution_time"), res.get("time"), fj, flush=True)
print("ALLDONE", flush=True)
