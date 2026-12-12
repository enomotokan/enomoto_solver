"""LCGBANK の残り秒を手間で数える直し (7.11 節) の P58 1T の決定性: リポジトリの根から python analysis/worse_primal_20261211/det_bank.py [並べる数]
P58 × 1T × 種 1 × 60 秒を、今の先端で 2 回 (rep 1・2) 解く。ENOMOTO_* は外し、OPENBLAS_NUM_THREADS=1。
済んだ行は飛ばす (同じ命令で続きから)。結果は res_det_bank.jsonl (1 行 1 回)。まとめ: det_bank.py summ"""
import json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "analysis" / "cbcimpl_20261029"))
from probs import PROBS  # noqa: E402

TL = 60
OUT = Path(__file__).parent / "res_det_bank.jsonl"
COMMIT = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()


def one(key):
    p, rep = key
    env = {k: x for k, x in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENOMOTO_T_MIP_SEED="1", OPENBLAS_NUM_THREADS="1")
    cmd = [sys.executable, str(ROOT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(ROOT / ".miplib_cache" / f"{p}.mps"),
           "--time-limit", str(TL), "--threads", "1"]
    t = time.time()
    try:
        pr = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=TL * 3 + 60)
        res = json.loads(pr.stdout.strip().splitlines()[-1]) if pr.stdout.strip() else {"status": "crash", "rc": pr.returncode}
    except subprocess.TimeoutExpired:
        res = {"status": "hang"}
    row = {"problem": p, "rep": rep, "commit": COMMIT, "wall": round(time.time() - t, 1),
           **{k: res.get(k) for k in ("status", "objective", "bound", "nodes", "time")}}
    with open(OUT, "a") as f:
        f.write(json.dumps(row) + "\n")


def summ():
    rows = [json.loads(l) for l in open(OUT)]
    by = {}
    for r in rows:
        by.setdefault(r["problem"], {})[r["rep"]] = r
    same, diff = [], []
    for p, d in by.items():
        if 1 in d and 2 in d:
            a, b = d[1], d[2]
            k = lambda r: (r["status"], r["nodes"], r["objective"], r["bound"])
            (same if k(a) == k(b) else diff).append((p, a, b))
    print(f"一致 {len(same)} 問、食い違い {len(diff)} 問")
    for p, a, b in diff:
        print(p, (a["status"], a["nodes"], a["objective"]), (b["status"], b["nodes"], b["objective"]))


if __name__ == "__main__":
    if sys.argv[1:2] == ["summ"]:
        summ()
        sys.exit()
    done = {(r["problem"], r["rep"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
    keys = [(p, rep) for rep in (1, 2) for p in PROBS if (p, rep) not in done]
    with ThreadPoolExecutor(int(sys.argv[1]) if len(sys.argv) > 1 else 1) as ex:
        list(ex.map(one, keys))
