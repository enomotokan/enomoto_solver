"""木の衝突の解析・節のプールの伝播の時間の割合を測る: python run.py → res.jsonl (1 行 1 回、途中から再開できる)。ログは logs/ (コミットしない)。
診断 `ENOMOTO_MIP_TREECONF_DIAG=1` (解き方は変えない) の `TREECONF:` の最後の行を取る。呼び方は scripts/run_miplib_benchmark.py の --worker-ours。
問題 × {def, hyb} × {1, 4 スレッド}、種 1、60 秒。hyb = `ENOMOTO_MIP_HYBRID=elrapgtufn ENOMOTO_MIP_NODEROLE=rtc ENOMOTO_MIP_LCGGAP=su`。"""
import json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
PROBS = ["chromaticindex512-7", "bnatt500", "mzzv42z", "neos-662469", "mik-250-20-75-4", "markshare_4_0", "pk1"]
CONFS = {"def": {}, "hyb": {"ENOMOTO_MIP_HYBRID": "elrapgtufn", "ENOMOTO_MIP_NODEROLE": "rtc", "ENOMOTO_MIP_LCGGAP": "su"}}
TL = 60
OUT = D / "res.jsonl"
done = {(r["problem"], r["conf"], r["threads"]) for r in map(json.loads, OUT.read_text().splitlines())} if OUT.exists() else set()
(D / "logs").mkdir(exist_ok=True)
for p in PROBS:
    mps = rb.fetch(p, WT / ".miplib_cache")
    for th in (1, 4):
        for c, ex in CONFS.items():
            if (p, c, th) in done:
                continue
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update(ENOMOTO_MIP_THREADS=str(th), ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_TREECONF_DIAG="1", ENOMOTO_MIP_LOG="1")
            env.update(ex)
            t0 = time.time()
            r = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", str(th)],
                               cwd=WT, env=env, capture_output=True, text=True, timeout=TL + 600)
            (D / "logs" / f"{p}_{c}_t{th}.log").write_text(r.stderr)
            try:
                res = json.loads([l for l in r.stdout.splitlines() if l.startswith("{")][-1])
            except Exception:  # noqa: BLE001
                res = {"status": "crash"}
            tc = [l for l in r.stderr.splitlines() if l.startswith("TREECONF:")]
            m = re.search(r"tree ([\d.]+)s \(sum over (\d+).*?conflict analysis ([\d.]+)s \(([\d.NaN]+)%, (\d+) calls\); clause pool propagation ([\d.]+)s \(([\d.NaN]+)%, (\d+) calls\)", tc[-1]) if tc else None
            g = m.groups() if m else None
            # LCG の腕の秒 (HYBRID の最後の行)
            hy = [l for l in r.stderr.splitlines() if l.startswith("MIP: HYBRID t:")]
            lcg = re.search(r"LCG ([\d.]+) ", hy[-1].split("secs", 1)[1]) if hy else None
            row = {"problem": p, "conf": c, "threads": th, "result": res, "wall": round(time.time() - t0, 1),
                   "tree_s": float(g[0]) if g else None, "tree_threads": int(g[1]) if g else None,
                   "anal_s": float(g[2]) if g else None, "anal_calls": int(g[4]) if g else None,
                   "prop_s": float(g[5]) if g else None, "prop_calls": int(g[7]) if g else None,
                   "lcg_arm_s": float(lcg.group(1)) if lcg else None, "treeconf": tc[-1] if tc else None}
            with open(OUT, "a") as f:
                f.write(json.dumps(row) + "\n")
            print(p, th, c, res.get("status"), row["tree_s"], row["anal_s"], row["prop_s"], row["lcg_arm_s"], flush=True)
print("all-done")
