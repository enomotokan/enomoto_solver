"""試作 TCUTLAZY (木のノードの LP で働いていないカットの行を外し、破られたら戻す) の計測: python run_tcl.py 名前 腕,... 種,... 問題の組 [秒]。
腕: def_t1・def_t4 (既定。ENOMOTO_MIP_TCUTLAZY=stat で外さずに数だけ取る)・tcl_t1・tcl_t4 (ENOMOTO_MIP_TCUTLAZY=1)。
問題の組: p58 (analysis/scipslow_20261119/shards_P.json の 58 問) か、問題名を , で並べたもの。秒は既定 600。
res_<名前>.jsonl に足し、途中から再開できる。同じ (問題, 種) の腕は続けて回す。ログ全体は REGR_LOGDIR に置く (コミットしない)。
analysis/alnsarm_20261213/run.py の写し (腕と、ログから拾う行だけ替えた)。"""
import json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
LOGDIR = Path(os.environ.get("REGR_LOGDIR", "/tmp/claude-0/s/614882342025/scratchpad/regr_logs"))
LOGDIR.mkdir(parents=True, exist_ok=True)
CFGS = {}
for th in ("t1", "t4"):
    CFGS[f"def_{th}"] = {"ENOMOTO_MIP_TCUTLAZY": "stat"}
    CFGS[f"tcl_{th}"] = {"ENOMOTO_MIP_TCUTLAZY": "1"}
NAME, cfgs, seeds, pset = sys.argv[1], sys.argv[2].split(","), [int(x) for x in sys.argv[3].split(",")], sys.argv[4]
TL = float(sys.argv[5]) if len(sys.argv) > 5 else 600.0
if pset == "p58":
    probs = sorted({x[0] for s in json.loads((WT / "analysis/scipslow_20261119/shards_P.json").read_text())["shards"] for x in s})
else:
    probs = pset.split(",")
mine = [(p, c, s) for p in probs for s in seeds for c in cfgs]
OUT = D / f"res_{NAME}.jsonl"
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        if l.strip():
            r = json.loads(l)
            done.add((r["problem"], r["cfg"], r["seed"]))


def TH(cfg):
    return "1" if cfg.endswith("_t1") else "4"


def run(p, cfg, seed, mps):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(CFGS[cfg])
    env.update({"ENOMOTO_MIP_THREADS": TH(cfg), "ENOMOTO_T_MIP_SEED": str(seed), "OPENBLAS_NUM_THREADS": "1",
                "ENOMOTO_MIP_TRACE_INC": "1", "ENOMOTO_MIP_LOG": "1"})
    lp = LOGDIR / f"{NAME}_{p}_{cfg}_s{seed}.err"
    t0 = time.time()
    with open(lp, "w") as ef:
        pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", TH(cfg)],
                              cwd=WT, env=env, stdout=subprocess.PIPE, stderr=ef, text=True)
        try:
            out, _ = pr.communicate(timeout=TL + 300)
        except subprocess.TimeoutExpired:
            pr.kill()
            out, _ = pr.communicate()
    try:
        res = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
    except Exception:  # noqa: BLE001
        res = {"status": "crash", "returncode": pr.returncode}
    lines = open(lp, errors="replace").read().splitlines()
    if str(res.get("status")) == "not_solved" or str(res.get("status")).startswith("crash"):
        res["stderr_tail"] = lines[-60:]
    tr = [[float(t), float(z)] for _, t, z in (l.split() for l in lines if l.startswith("MIP-INC ") and len(l.split()) == 3)]
    obj = res.get("objective")
    if tr and isinstance(obj, (int, float)) and abs(obj + tr[-1][1]) < abs(obj - tr[-1][1]):
        tr = [[t, -z] for t, z in tr]
    res["trace"] = tr
    # スレッドごとの TCUTLAZY の数 (外した回数・行、戻した行、ノードの LP のカットの行の平均)
    tcl = [l for l in lines if l.startswith("MIP: TCUTLAZY stats")]
    return res, tcl, round(time.time() - t0, 1), str(lp)


for p, cfg, seed in mine:
    if (p, cfg, seed) in done:
        continue
    for attempt in range(5):
        try:
            mps = rb.fetch(p, WT / ".miplib_cache")
            break
        except Exception as e:  # noqa: BLE001
            err = e
            time.sleep(30)
    else:
        with open(OUT, "a") as f:
            f.write(json.dumps({"problem": p, "cfg": cfg, "seed": seed, "result": {"status": "fetch_error", "error": str(err)[:200]}}) + "\n")
        continue
    res, tcl, wall, lp = run(p, cfg, seed, mps)
    commit = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=9", "HEAD"], capture_output=True, text=True).stdout.strip()
    with open(OUT, "a") as f:
        f.write(json.dumps({"problem": p, "cfg": cfg, "seed": seed, "tl": TL, "commit": commit, "result": res, "tcl": tcl, "wall": wall, "log": lp,
                            "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
    print(p, cfg, seed, res.get("status"), res.get("time"), res.get("objective"), res.get("nodes"), flush=True)
