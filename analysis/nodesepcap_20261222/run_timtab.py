"""NODESEPCAP の腕 c の確かめの (3) (HEAD5 の依頼 2026-12-22、HwBw の台)。リポジトリの根から:
    python3 analysis/nodesepcap_20261222/run_timtab.py   # timtab1 × 1T・4T × 種 1〜3 × 2 腕、300 秒 → res_timtab_HwBw.jsonl
- 腕は def (`ENOMOTO_MIP_NODESEPCAP=t`、診断だけ) と c (`ct`)。診断の行 (`MIP: NODESEPCAP ...`) は結果の行の diag に入れる。
- 解くのは版 118172a63 の build (別の作業木 /home/user/es_base を `PYTHONPATH` で読む。環境変数 NSC_PY で変えられる)。
- 同じ (スレッド, 種) の腕は続けて解く。止めても同じコマンドで続きから回る。計測中の印を置く。drop_caches は使わない。"""
import json, os, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent
ROOT = D.parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
PY = os.environ.get("NSC_PY", "/home/user/es_base/python")
SRC = subprocess.run(["git", "-C", str(Path(PY).parent), "rev-parse", "--short=10", "HEAD"], capture_output=True, text=True).stdout.strip()
TL = 300
ARMS = {"def": {"ENOMOTO_MIP_NODESEPCAP": "t"}, "c": {"ENOMOTO_MIP_NODESEPCAP": "ct"}}
OUT = D / "res_timtab_HwBw.jsonl"
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        r = json.loads(l)
        if r["result"].get("status") not in ("crash", "killed"): done.add((r["threads"], r["arm"], r["seed"]))
M = Path(subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()) / "measuring"
M.write_text(f"pid {os.getpid()}\nwhat nodesepcap timtab1 → {OUT.name}\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
try:
    mps = rb.fetch("timtab1", ROOT / ".miplib_cache")
    for th in (1, 4):
        for seed in (1, 2, 3):
            for arm, aenv in ARMS.items():
                if (th, arm, seed) in done: continue
                env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
                env.update(OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED=str(seed), PYTHONPATH=PY, **aenv)
                t0 = time.time()
                with tempfile.TemporaryFile("w+") as ef:
                    try:
                        pr = subprocess.run([sys.executable, str(ROOT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", str(th)],
                                            cwd="/", env=env, stdout=subprocess.PIPE, stderr=ef, text=True, timeout=TL + 300)
                        out = pr.stdout
                    except subprocess.TimeoutExpired:
                        out = None
                    ef.seek(0)
                    diag = [l.strip() for l in ef.read().splitlines() if "NODESEPCAP" in l]
                if out is None: res = {"status": "killed"}
                else:
                    js = [l for l in out.splitlines() if l.startswith("{")]
                    res = json.loads(js[-1]) if js else {"status": "crash", "returncode": pr.returncode}
                row = {"problem": "timtab1", "threads": th, "arm": arm, "seed": seed, "env": aenv, "tl": TL, "result": res, "diag": diag,
                       "wall": round(time.time() - t0, 1), "src": SRC, "host": "HwBw"}
                with open(OUT, "a") as f: f.write(json.dumps(row) + "\n")
                print(th, seed, arm, res.get("status"), round(res.get("time") or 0, 1), res.get("nodes"), flush=True)
finally:
    if M.exists() and M.read_text().startswith(f"pid {os.getpid()}\n"): M.unlink()
