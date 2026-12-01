"""条件を正しくした数え直し (9 節、ENOMOTO_MIP_HIDNET_COUNT=sx、結果は strict.jsonl)。もとは count.py: 隠れた網の数え (analysis/hidnet_20261201): P の 58 問 (analysis/cbcimpl_20261029/probs.py) と 240 問 (analysis/cut1t_20261129/problems.json の all) の
重複を除いた 256 問を、`ENOMOTO_MIP_HIDNET_COUNT=x` (前処理の後で数えて止める) で 1 スレッドで回し、`HIDNET COUNT:` の行を count.jsonl に 1 問 1 行で書く。
使い方 (リポジトリの根から): python analysis/hidnet_20261201/count.py [同時の数、既定 4]。既にある問題は飛ばす。1 問 600 秒で打ち切る。
(analysis/mcfrepair_20261130/count.py (HJZ2) と同じ問題・同じ回し方。)"""
import json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "analysis/cbcimpl_20261029"))
sys.path.insert(0, str(WT / "scripts"))
from probs import PROBS  # noqa: E402
ALL = list(dict.fromkeys(PROBS + json.load(open(WT / "analysis/cut1t_20261129/problems.json"))["all"]))
OUT = D / "strict.jsonl"
TAG = "HIDNET STRICT:"
NPAR = int(sys.argv[1]) if len(sys.argv) > 1 else 4
done = {json.loads(l)["problem"] for l in open(OUT)} if OUT.exists() else set()


def one(p):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update({"ENOMOTO_MIP_THREADS": "1", "ENOMOTO_MIP_HIDNET_COUNT": "sx"})
    t0 = time.time()
    try:
        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"), "--time-limit", "600", "--threads", "1"],
                            cwd=WT, env=env, capture_output=True, text=True, timeout=600)
        line = next((l for l in pr.stderr.splitlines() if l.startswith(TAG)), None)
        st = "ok" if line else "noline"
    except subprocess.TimeoutExpired:
        line, st = None, "timeout"
    row = {"problem": p, "status": st, "wall": round(time.time() - t0, 1), "line": line}
    with open(OUT, "a") as f:
        f.write(json.dumps(row) + "\n")
    print(p, st, row["wall"], flush=True)


with ThreadPoolExecutor(NPAR) as ex:
    list(ex.map(one, [p for p in ALL if p not in done]))
