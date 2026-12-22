"""NODESEPCAP の計測 (HEAD5 の依頼 2026-12-22、GtTw の台)。リポジトリの根から:
    python3 analysis/nodesepcap_20261222/run_gttw.py 1   # 11 問 × 種 1〜3 × 2 腕、1T・600 秒、診断 t つき → res1_GtTw.jsonl
    NSC_PROBS=seymour1,mas76 NSC_HOST=Jhri python3 ... 1  # 問題を絞り、結果を res1_Jhri.jsonl に (台を分けるとき)
    python3 analysis/nodesepcap_20261222/run_gttw.py 2   # P58 × 種 1〜3 × 2 腕、1T・60 秒、診断なし → res2_GtTw.jsonl
- 腕は def (既定) と u (`ENOMOTO_MIP_NODESEPCAP=u`)。段 1 では診断の t を両腕に付ける (def は `t`、u は `ut`)。
  段 1 の最初の (pg, 種 1) だけ、env なしの腕 def0 も解き、t を付けても道筋 (ノード数・目的値) が変わらないことを見る。
- 打ち切り値なし。同じ (問題, 種) の腕は続けて解く。解き方はハーネス --worker-ours (ENOMOTO_ を外し、種と腕の変数だけ置く)。
- 診断の行 (`MIP: NODESEPCAP ...`) は stderr から拾って結果の行の diag に入れる。
- 止めても同じコマンドで続きから回る (crash・killed はやり直す)。計測中の印を置く。drop_caches は使わない。"""
import json, os, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent
ROOT = D.parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "analysis/cbcimpl_20261029"))
import run_miplib_benchmark as rb  # noqa: E402
from probs import PROBS as P58  # noqa: E402

STAGE = sys.argv[1]
assert STAGE in ("1", "2"), "段は 1 か 2"
SEEDS = (1, 2, 3)
if STAGE == "1":
    PROBS = ["pg", "nexp-150-20-8-5", "n5-3", "beasleyC3", "unitcal_7", "sct2", "csched008", "seymour1", "neos-911970", "k16x240b", "mas76"]
    TL = 600
    ARMS = {"def": {"ENOMOTO_MIP_NODESEPCAP": "t"}, "u": {"ENOMOTO_MIP_NODESEPCAP": "ut"}}
else:
    PROBS = list(P58)
    TL = 60
    ARMS = {"def": {}, "u": {"ENOMOTO_MIP_NODESEPCAP": "u"}}
HOST = os.environ.get("NSC_HOST", "GtTw")
if os.environ.get("NSC_PROBS"): PROBS = [p for p in PROBS if p in os.environ["NSC_PROBS"].split(",")]  # 台を分けるとき (例: NSC_PROBS=seymour1,mas76)
OUT = D / f"res{STAGE}_{HOST}.jsonl"
SRC = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--short=10", "HEAD"], capture_output=True, text=True).stdout.strip()


def env_for(arm_env, seed):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env["OPENBLAS_NUM_THREADS"] = "1"
    env["ENOMOTO_T_MIP_SEED"] = str(seed)
    env.update(arm_env)
    return env


done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        r = json.loads(l)
        if r["result"].get("status") not in ("crash", "killed"): done.add((r["problem"], r["arm"], r["seed"]))
M = Path(subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()) / "measuring"
M.write_text(f"pid {os.getpid()}\nwhat nodesepcap 段 {STAGE} → {OUT.name}\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
try:
    for prob in PROBS:
        mps = rb.fetch(prob, ROOT / ".miplib_cache")
        for seed in SEEDS:
            arms = dict(ARMS)
            if STAGE == "1" and prob == "pg" and seed == 1: arms = {"def0": {}, **arms}
            for arm, aenv in arms.items():
                if (prob, arm, seed) in done: continue
                t0 = time.time()
                with tempfile.TemporaryFile("w+") as ef:
                    try:
                        pr = subprocess.run([sys.executable, str(ROOT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", "1"],
                                            cwd="/", env=env_for(aenv, seed), stdout=subprocess.PIPE, stderr=ef, text=True, timeout=TL + 300)
                        out = pr.stdout
                    except subprocess.TimeoutExpired:
                        out = None
                    ef.seek(0)
                    diag = [l.strip() for l in ef.read().splitlines() if "NODESEPCAP" in l]
                if out is None: res = {"status": "killed"}
                else:
                    js = [l for l in out.splitlines() if l.startswith("{")]
                    res = json.loads(js[-1]) if js else {"status": "crash", "returncode": pr.returncode}
                row = {"problem": prob, "arm": arm, "seed": seed, "env": aenv, "tl": TL, "result": res, "diag": diag,
                       "wall": round(time.time() - t0, 1), "src": SRC, "host": HOST}
                with open(OUT, "a") as f: f.write(json.dumps(row) + "\n")
                print(prob, seed, arm, res.get("status"), round(res.get("time") or 0, 1), res.get("nodes"), flush=True)
finally:
    if M.exists() and M.read_text().startswith(f"pid {os.getpid()}\n"): M.unlink()
