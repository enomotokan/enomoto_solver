"""倉庫を外す前後の P58 1T のノード数と決定性 (README 8 節): リポジトリの根から python analysis/globalshare_20261213/det.py <名札> [並べる数]
P58 × 1T × 種 1 × 60 秒を、入っている enomoto_solver で 1 回解く (名札で前後・回を分ける。例: before、after1、after2)。
ENOMOTO_* は外し、OPENBLAS_NUM_THREADS=1。済んだ行は飛ばす。結果は res_det.jsonl。
まとめ: det.py summ <名札 A> <名札 B> (両方で時間内に解けた問題の、状態・目的値・下界・ノード数の一致を数える)"""
import json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "analysis" / "cbcimpl_20261029"))
from probs import PROBS  # noqa: E402

TL = 60
OUT = Path(__file__).parent / "res_det.jsonl"


def one(key):
    p, tag = key
    env = {k: x for k, x in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENOMOTO_T_MIP_SEED="1", OPENBLAS_NUM_THREADS="1")
    cmd = [sys.executable, str(ROOT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(ROOT / ".miplib_cache" / f"{p}.mps"), "--time-limit", str(TL), "--threads", "1"]
    t = time.time()
    try:
        pr = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=TL * 3 + 60)
        js = [l for l in pr.stdout.splitlines() if l.startswith("{")]
        res = json.loads(js[-1]) if js else {"status": "crash", "rc": pr.returncode}
    except subprocess.TimeoutExpired:
        res = {"status": "hang"}
    row = {"problem": p, "tag": tag, "wall": round(time.time() - t, 1), **{k: res.get(k) for k in ("status", "objective", "bound", "nodes", "time")}}
    with open(OUT, "a") as f:
        f.write(json.dumps(row) + "\n")


def summ(a, b):
    rows = [json.loads(l) for l in open(OUT)]
    by = {}
    for r in rows:
        by.setdefault(r["problem"], {})[r["tag"]] = r
    same, diff, skip = [], [], []
    for p, d in sorted(by.items()):
        if a not in d or b not in d:
            continue
        ra, rb = d[a], d[b]
        if ra["status"] != "optimal" or rb["status"] != "optimal":
            skip.append(p)
            continue
        k = ("status", "objective", "bound", "nodes")
        (same if all(ra[x] == rb[x] for x in k) else diff).append(p)
    print(f"{a} と {b}: 両方で時間内に解けた {len(same) + len(diff)} 問のうち、状態・目的値・下界・ノード数が全部一致 {len(same)} 問、食い違い {len(diff)} 問 (時間切れを含むので除いた {len(skip)} 問)")
    for p in diff:
        print("  食い違い:", p, {t: {x: by[p][t][x] for x in ("objective", "nodes", "time")} for t in (a, b)})


if __name__ == "__main__":
    if sys.argv[1] == "summ":
        summ(sys.argv[2], sys.argv[3])
        sys.exit()
    tag = sys.argv[1]
    k = int(sys.argv[2]) if len(sys.argv) > 2 else 2
    done = set()
    if OUT.exists():
        for l in OUT.read_text().splitlines():
            r = json.loads(l)
            done.add((r["problem"], r["tag"]))
    todo = [(p, tag) for p in PROBS if (p, tag) not in done]
    with ThreadPoolExecutor(k) as ex:
        list(ex.map(one, todo))
