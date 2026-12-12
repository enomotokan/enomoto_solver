"""段階 1: 外側の問題の自由な列の連結成分を数える (診断 `ENOMOTO_MIP_DEBUG_COMPONENTS`、動きは変えない)。
問題: MIPLIB 2017 の 240 問 (analysis/combo3_20261126/s2/problems.json) と P の 58 問 (analysis/cbcimpl_20261029/probs.py) の和集合。
1 スレッド・種 1・60 秒 (再スタートの後の成分も、60 秒の中で起きたものは数える)。ソルバーは同時に 1 つ。
使い方 (リポジトリの根から): python analysis/components_20261201/run.py [K N]  → res_sK.jsonl (K N を省くと res.jsonl に全部)。
済んだ問題は飛ばすので、止まったら同じ命令で続きから回る。"""
import json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts")); sys.path.insert(0, str(WT / "analysis/cbcimpl_20261029"))
import run_miplib_benchmark as rb  # noqa: E402
from probs import PROBS  # noqa: E402
A = json.loads((WT / "analysis/combo3_20261126/s2/problems.json").read_text())["all"]
ALL = list(A) + [p for p in PROBS if p not in A]
TL = 60
if len(sys.argv) > 2:
    K, N = int(sys.argv[1]), int(sys.argv[2]); mine = ALL[K::N]; OUT = D / f"res_s{K}.jsonl"
else:
    mine = ALL; OUT = D / "res.jsonl"
done = set()
if OUT.exists():
    done = {json.loads(l)["problem"] for l in OUT.read_text().splitlines() if l.strip()}
for p in mine:
    if p in done:
        continue
    t0 = time.time()
    try:
        mps = rb.fetch(p, WT / ".miplib_cache")
    except Exception as e:  # noqa: BLE001
        with open(OUT, "a") as f:
            f.write(json.dumps({"problem": p, "inP": p in PROBS, "in240": p in A, "result": {"status": "fetch_error", "err": str(e)[:200]}, "comp": []}) + "\n")
        continue
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update({"ENOMOTO_MIP_THREADS": "1", "ENOMOTO_T_MIP_SEED": "1", "ENOMOTO_MIP_DEBUG_COMPONENTS": "1"})
    try:
        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", "1"],
                            cwd=WT, env=env, capture_output=True, text=True, timeout=TL + 600)
        res = [l for l in pr.stdout.splitlines() if l.startswith("{")]
        result = json.loads(res[-1]) if res else {"status": "crash"}
        comp = [l for l in pr.stderr.splitlines() if l.startswith("COMP:")]
    except subprocess.TimeoutExpired as e:
        result = {"status": "hang"}
        err = e.stderr.decode() if isinstance(e.stderr, bytes) else (e.stderr or "")
        comp = [l for l in err.splitlines() if l.startswith("COMP:")]
    with open(OUT, "a") as f:
        f.write(json.dumps({"problem": p, "inP": p in PROBS, "in240": p in A, "result": result, "comp": comp, "wall": round(time.time() - t0, 1)}) + "\n")
    print(p, result.get("status"), round(time.time() - t0, 1), len(comp), flush=True)
