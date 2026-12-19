"""7 節の P の比べ: 今回の直し一式を入れた形 (fix、既定) と、4 つを全部 =0 にした形 (off) を、P の 58 問
(analysis/scipslow_20261119/shards_P.json)・60 秒で比べる。同じ (問題, 種) の 2 つの腕は同じ機械で続けて回す。
分担: python analysis/speedup_20261204/prun.py <スレッド数 1|4> <種 1〜3> → analysis/speedup_20261204/p_t<スレッド>_s<種>.jsonl
(途中から再開できる。2 時間で止まったら同じコマンドで続ける)。各行にビルドの git の版 (commit) を書く。"""
import json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
P = sorted({x[0] for s in json.loads((WT / "analysis/scipslow_20261119/shards_P.json").read_text())["shards"] for x in s})
th, seed = int(sys.argv[1]), int(sys.argv[2])
OUT = D / f"p_t{th}_s{seed}.jsonl"
rows = [json.loads(l) for l in OUT.read_text().splitlines()] if OUT.exists() else []
done = {(r["problem"], r["cfg"]) for r in rows}
TL = 60
OFF = {"ENOMOTO_MIP_FEAS_EARLY_SPLIT": "0", "ENOMOTO_MIP_BG_DETERM_WAITCUT": "0", "ENOMOTO_MIP_PROBE_SEQ": "0", "ENOMOTO_MIP_CUTSEL_PROBE_WORK": "0"}
commit = subprocess.run(["git", "rev-parse", "--short=9", "HEAD"], cwd=WT, capture_output=True, text=True).stdout.strip()
def run(p, cfg):
    mps = rb.fetch(p, WT / ".miplib_cache")
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update({"ENOMOTO_MIP_THREADS": str(th), "ENOMOTO_T_MIP_SEED": str(seed), "ENOMOTO_MIP_LOG": "1"})
    if cfg == "off": env.update(OFF)
    t0 = time.time()
    pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", str(th)],
                          cwd=WT, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try: out, err = pr.communicate(timeout=TL + 600)
    except subprocess.TimeoutExpired:
        pr.kill(); out, err = pr.communicate()
    try: res = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
    except Exception: res = {"status": "crash", "returncode": pr.returncode}  # noqa: BLE001
    res.pop("trace", None)
    m = re.search(r"TRSTAT: tree start outer ([\d.]+)", err)
    return {"problem": p, "seed": seed, "threads": th, "cfg": cfg, "result": res, "commit": commit,
            "tree_start": float(m.group(1)) if m else None,
            "waitcut": len(re.findall(r"BG_DETERM_WAITCUT: waiting", err)), "probe_pool": len(re.findall(r"cut selection probe \(.*-> pool", err)),
            "wall": round(time.time() - t0, 1)}
for p in P:
    for cfg in ("fix", "off"):
        if (p, cfg) in done: continue
        r = run(p, cfg); rows.append(r)
        with open(OUT, "a") as f: f.write(json.dumps(r) + "\n")
        print(json.dumps({k: r[k] for k in ("problem", "seed", "threads", "cfg")} | {"status": r["result"].get("status"), "time": r["result"].get("time")}), flush=True)
print("PRUN_DONE", flush=True)
