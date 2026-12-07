"""試作 ENOMOTO_MIP_TPOOL (木の学んだ節のプールを LCG と同じ形に) を P (MIPLIB の 58 問、analysis/cbcimpl_20261029/probs.py) で既定と比べる:
python wide.py [秒 (既定 60)]
- tp は `TPOOL=1` (2026-12-07 から `s` を含む)。`s` を入れる前の tp の行は cfg を tp0_t1・tp0_t4 に改名して残した。
- 種 1〜3、1T・4T。同じ (問題, 種) の 4 回 (def・tp × 1T・4T) は同じ機械で続けて解き、組ごとに順を回して入れ替える。
- 結果は wide.jsonl に 1 行ずつ (同じ (問題, 設定, 種) は飛ばすので、止めても同じコマンドで続きから回る)。
  行には LCGBANK の最後の行 (LCG の秒・全体の秒) を入れる。
- ログは logs/ (gzip、コミットしない)。"""
import gzip, json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "analysis" / "cbcimpl_20261029"))
from probs import PROBS  # noqa: E402
(D / "logs").mkdir(exist_ok=True)
TL = float(sys.argv[1]) if len(sys.argv) > 1 else 60.0
OUT = D / "wide.jsonl"
CF = [("def", 1), ("tp", 1), ("def", 4), ("tp", 4)]
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        r = json.loads(l)
        if r["result"].get("status") != "crash":
            done.add((r["problem"], r["cfg"], r["seed"]))
commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=WT, capture_output=True, text=True).stdout.strip()
BANK = re.compile(r"LCG ([\d.]+)s of ([\d.]+)s \(([\d.]+)s\)")
EFF = re.compile(r"LCGBANK eff: share (\S+) LCG progress (\S+) \(a (\S+) b (\S+)\) in (\S+)s, tree (\S+) in (\S+)s")
for i, p in enumerate(PROBS):
    for seed in (1, 2, 3):
        k = (i + seed) % len(CF)
        for lb, th in CF[k:] + CF[:k]:
            c = f"{lb}_t{th}"
            if (p, c, seed) in done:
                continue
            env = {kk: v for kk, v in os.environ.items() if not kk.startswith("ENOMOTO_")}
            env.update(ENOMOTO_MIP_THREADS=str(th), ENOMOTO_T_MIP_SEED=str(seed), ENOMOTO_MIP_LOG="1")
            if lb == "tp":
                env["ENOMOTO_MIP_TPOOL"] = "1"
            log = D / "logs" / f"w_{p}_{c}_s{seed}.log"
            t0 = time.time()
            try:
                with open(log, "w") as f:
                    pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"),
                                         "--time-limit", str(int(TL)), "--threads", str(th)], cwd=WT, env=env, stdout=subprocess.PIPE, stderr=f, text=True, timeout=TL + 300)
                js = [l for l in pr.stdout.splitlines() if l.startswith("{")]
                res = json.loads(js[-1]) if js else {"status": "crash", "returncode": pr.returncode}
            except subprocess.TimeoutExpired:
                res = {"status": "killed"}
            res.pop("x", None)
            txt = log.read_text(errors="replace").splitlines()
            bank = [m for m in map(BANK.search, txt) if m]
            ef = [m for m in map(EFF.search, txt) if m]
            row = {"problem": p, "cfg": c, "seed": seed, "tl": TL, "result": res,
                   "lcg_bank": [float(bank[-1][1]), float(bank[-1][3])] if bank else None,
                   "eff": [float(x) for x in ef[-1].groups()] if ef else None, "wall": round(time.time() - t0, 1), "commit": commit}
            with open(OUT, "a") as f:
                f.write(json.dumps(row) + "\n")
            with open(log, "rb") as fi, gzip.open(str(log) + ".gz", "wb") as fo:
                fo.write(fi.read())
            log.unlink()
            print(p, c, seed, res.get("status"), res.get("objective"), res.get("time"), row["lcg_bank"], flush=True)
print("ALLDONE", flush=True)
