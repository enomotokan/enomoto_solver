"""試作 ENOMOTO_MIP_TREEEFF_MAX の確かめ (HEAD5 の依頼 2026-12-23、README.md 2 節)。リポジトリの根から:
    OPENBLAS_NUM_THREADS=1 python3 analysis/v031cmp_20261223/rdrp/run_max.py [組]
- 腕: def (既定) と max (ENOMOTO_MIP_TREEEFF_MAX=1)。どちらも作業木 ES_MAX (既定 /home/user/es_tmax、試作を入れた版をビルドしたもの) の python/ を読む。
- 組 a (既定): rd-rplusc-21・wachplan × 種 1〜3 × 4T・1T。組 b: f を入れた時に動いた問題 (analysis/treef_20261209) の
  csched008・rococoC10-001000・eil33-2・timtab1・neos-911970・mc11 × 種 1〜3 × 4T・1T。600 秒。同じ (問題, スレッド, 種) の 2 腕は続けて回す。
- 環境は ENOMOTO_ を外し、種・スレッド数・OPENBLAS_NUM_THREADS=1・ENOMOTO_MIP_LOG=1 (表示だけ) を置く。ハーネスは作業木のもの。
- スレッドは環境変数 MAX_THREADS (既定 4,1)、結果の名前は MAX_OUT (既定 res_max.jsonl) で変えられる。
- 標準エラーは logs_max/<問題>_t<スレッド>_s<種>_<腕>.log.gz。結果は res_max.jsonl (行に木の中の再スタートの判定 TRSTAT の行を入れる)。
  止めても同じコマンドで続きから回る (crash・killed はやり直す)。計測中の印を置く。"""
import atexit, gzip, json, os, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent; ROOT = D.parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
WT = Path(os.environ.get("ES_MAX", "/home/user/es_tmax"))
TL = 600
GROUP = sys.argv[1] if len(sys.argv) > 1 else "a"
PROBS = {"a": ["rd-rplusc-21", "wachplan"], "b": ["csched008", "rococoC10-001000", "eil33-2", "timtab1", "neos-911970", "mc11"]}[GROUP]
ARMS = {"def": {}, "max": {"ENOMOTO_MIP_TREEEFF_MAX": "1"}}
JOBS = []
THS = [int(x) for x in os.environ.get("MAX_THREADS", "4,1").split(",")]  # 分担: 4T は HJZ2、1T は Ei45 (MAX_THREADS=4 / 1)
for th in THS:
    for p in PROBS:
        for s in (1, 2, 3):
            JOBS += [(p, th, s, a) for a in (["def", "max"] if (s + th) % 2 else ["max", "def"])]
OUT = D / os.environ.get("MAX_OUT", "res_max.jsonl"); LOGS = D / "logs_max"; LOGS.mkdir(exist_ok=True)


def env_for(arm, th, seed):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env["PYTHONPATH"] = str(WT / "python") + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    env.update({"OPENBLAS_NUM_THREADS": "1", "ENOMOTO_T_MIP_SEED": str(seed), "ENOMOTO_MIP_THREADS": str(th), "ENOMOTO_MIP_LOG": "1"})
    env.update(ARMS[arm])
    return env


VER = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=10", "HEAD"], capture_output=True, text=True).stdout.strip()
if subprocess.run(["git", "-C", str(WT), "diff", "--quiet", "HEAD", "--", "src", "python", "Cargo.toml"]).returncode != 0:
    sys.exit(f"{WT} に変更がある")
if "treeeff_max" not in (WT / "src/mip/solver.rs").read_text():
    sys.exit(f"{WT} の版 {VER} に試作が入っていない")
p = subprocess.run([sys.executable, "-c", "import enomoto_solver as e; print(e.__file__)"], capture_output=True, text=True, env=env_for("def", 1, 1), cwd="/").stdout.strip()
if not p.startswith(str(WT / "python") + "/"):
    sys.exit(f"{WT}/python を読んでいない ({p})")
GD = Path(subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip())
(GD / "measuring").write_text(f"pid {os.getpid()}\nwhat rdrp TREEEFF_MAX {GROUP}\n")
atexit.register(lambda: (GD / "measuring").unlink(missing_ok=True))
done = set()
if OUT.exists():
    for r in map(json.loads, open(OUT)):
        if r["result"].get("status") not in ("crash", "killed"):
            done.add((r["problem"], r["threads"], r["seed"], r["arm"]))
for prob, th, seed, arm in JOBS:
    if (prob, th, seed, arm) in done:
        continue
    mps = rb.fetch(prob, ROOT / ".miplib_cache")
    t0 = time.time()
    with tempfile.TemporaryFile("w+") as ef:
        try:
            pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", str(th)],
                                cwd="/", env=env_for(arm, th, seed), stdout=subprocess.PIPE, stderr=ef, text=True, timeout=TL + 300)
            out, rc = pr.stdout, pr.returncode
        except subprocess.TimeoutExpired:
            out, rc = "", "killed"
        ef.seek(0); err = ef.read()
    try:
        res = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
    except Exception:  # noqa: BLE001
        res = {"status": "killed" if rc == "killed" else "crash", "returncode": rc}
    res.pop("trace", None); res.pop("x", None)
    with gzip.open(LOGS / f"{prob}_t{th}_s{seed}_{arm}.log.gz", "wt") as f:
        f.write(err)
    trs = [l[:600] for l in err.splitlines() if "TRSTAT: due" in l]
    row = {"problem": prob, "threads": th, "arm": arm, "seed": seed, "tl": TL, "commit": VER, "result": res,
           "trstat": trs[:40], "n_due": len(trs), "n_pass": sum(l.rstrip().endswith("guard pass") for l in trs),
           "wall": round(time.time() - t0, 1), "at": time.strftime("%m-%d %H:%M:%S")}
    with open(OUT, "a") as f:
        f.write(json.dumps(row) + "\n")
    print(prob, th, seed, arm, res.get("status"), round(res.get("time") or 0, 1), res.get("nodes"), "due", row["n_due"], "pass", row["n_pass"], flush=True)
print("all-done")
