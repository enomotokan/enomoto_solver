"""rd-rplusc-21 の 4T の遅れ (rand_t4_0b で v031 192 秒 → ed6cc9abda 496 秒) が新しい先端でも残るか (HEAD5 の依頼 2026-12-23)。リポジトリの根から:
    python3 analysis/v031cmp_20261223/rdrp/run.py
- 腕: v031 (../es_v031、c515cc5d5a)・ed6 (../es_tip23、ed6cc9abda)・new (../es_ta、NEW の版)・new_nof (new で ENOMOTO_MIP_TREEEFF=rpshg、後から足した確かめ)。4T・600 秒・種 1〜2。同じ種の 3 腕を続けて回す (並びは種で乱す)。
- 環境は v031cmp の run.py と同じ (ENOMOTO_ を外し、種・スレッド数・OPENBLAS_NUM_THREADS=1、PYTHONPATH の先頭に作業木の python/、ハーネスは es_v031 のもの)。
  どの段で時間を使っているかを見るため、3 腕とも ENOMOTO_MIP_LOG=1 を足す (表示だけ)。標準エラーは logs/<腕>_s<種>.log.gz。
- 結果は res.jsonl (続きから回る)。計測中の印を置く。"""
import atexit, gzip, json, os, random, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent; ROOT = D.parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
P = "rd-rplusc-21"; TH = 4; TL = 600; SEEDS = [1, 2]
NEW = "3efcafae9"
WT = {"v031": ROOT.parent / "es_v031", "ed6": ROOT.parent / "es_tip23", "new": ROOT.parent / "es_ta", "new_nof": ROOT.parent / "es_ta"}
# 確かめの腕 (2 回目に足した): new の作業木で ENOMOTO_MIP_TREEEFF を 0.3.1 の既定 rpshg にする (f を外す)
EXTRA = {"new_nof": {"ENOMOTO_MIP_TREEEFF": "rpshg"}}
HASH = {"v031": "c515cc5d5a", "ed6": "ed6cc9abda", "new": NEW, "new_nof": NEW}
HARN = WT["v031"] / "scripts/run_miplib_benchmark.py"
OUT = D / "res.jsonl"; LOGS = D / "logs"; LOGS.mkdir(exist_ok=True)


def env_for(arm, seed):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env["PYTHONPATH"] = str(WT[arm] / "python") + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    env.update({"OPENBLAS_NUM_THREADS": "1", "ENOMOTO_T_MIP_SEED": str(seed), "ENOMOTO_MIP_THREADS": str(TH), "ENOMOTO_MIP_LOG": "1"})
    env.update(EXTRA.get(arm, {}))
    return env


VER = {}
for arm, w in WT.items():
    h = subprocess.run(["git", "-C", str(w), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    if not h.startswith(HASH[arm]): sys.exit(f"{arm} の作業木 {w} の版 {h[:10]} が {HASH[arm]} でない")
    if subprocess.run(["git", "-C", str(w), "diff", "--quiet", "HEAD", "--", "src", "python", "Cargo.toml"]).returncode != 0: sys.exit(f"{w} に変更がある")
    p = subprocess.run([sys.executable, "-c", "import enomoto_solver as e; print(e.__file__)"], capture_output=True, text=True, env=env_for(arm, 1), cwd="/").stdout.strip()
    if not p.startswith(str(w / "python") + "/"): sys.exit(f"{arm} が {w}/python を読んでいない ({p})")
    VER[arm] = h[:10]
GD = Path(subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip())
(GD / "measuring").write_text(f"pid {os.getpid()}\nwhat rdrp\n")
atexit.register(lambda: (GD / "measuring").unlink(missing_ok=True))
done = {(r["arm"], r["seed"]) for r in map(json.loads, open(OUT)) if r["result"].get("status") not in ("crash", "killed")} if OUT.exists() else set()
mps = rb.fetch(P, ROOT / ".miplib_cache")
for seed in SEEDS:
    arms = list(WT); random.Random(f"rdrp|{seed}").shuffle(arms)
    for arm in arms:
        if (arm, seed) in done: continue
        t0 = time.time()
        with tempfile.TemporaryFile("w+") as ef:
            pr = subprocess.run([sys.executable, str(HARN), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", str(TH)], cwd="/", env=env_for(arm, seed),
                                stdout=subprocess.PIPE, stderr=ef, text=True, timeout=TL + 300)
            ef.seek(0); err = ef.read()
        try: res = json.loads([l for l in pr.stdout.splitlines() if l.startswith("{")][-1])
        except Exception: res = {"status": "crash", "returncode": pr.returncode}  # noqa: BLE001
        res.pop("trace", None)
        with gzip.open(LOGS / f"{arm}_s{seed}.log.gz", "wt") as f: f.write(err)
        with open(OUT, "a") as f:
            f.write(json.dumps({"problem": P, "threads": TH, "arm": arm, "seed": seed, "tl": TL, "commit": VER[arm], "result": res, "wall": round(time.time() - t0, 1), "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
        print(arm, seed, res.get("status"), res.get("time"), res.get("nodes"), res.get("root_bound"), res.get("first_solution_time"), flush=True)
print("all-done")
