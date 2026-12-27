"""python3 count256.py 作業木 出力.jsonl 腕 [問題の一覧]: 256 問を 1T 種 1・60 秒・4 本同時に回し (秒は比べない)、潜りの数えを取り出す。続きから回る。
腕は def か li。ended by nodes / depth は途中で止めた潜り、noinc は暫定解がない間に終わった潜りの数。"""
import json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]; WT = Path(sys.argv[1]); OUT = Path(sys.argv[2]); ARM = sys.argv[3]
LIST = Path(sys.argv[4]) if len(sys.argv) > 4 else MAIN / "analysis/errens_20261226/all256.txt"; TL = int(os.environ.get("TL", "60"))
sys.path.insert(0, str(WT / "scripts")); import run_miplib_benchmark as rb  # noqa: E402
done = {(r["arm"], r["problem"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(WT / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1")
if ARM == "li": env["ENOMOTO_MIP_PLUNGEDEEP"] = "li"
def one(p):
    if (ARM, p) in done: return
    try:
        mps = rb.fetch(p, MAIN / ".miplib_cache")
        q = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", "1"], env=env, capture_output=True, text=True, timeout=TL * 1.5 + 200, cwd="/")
        res = next((json.loads(l) for l in reversed(q.stdout.splitlines()) if l.startswith("{")), {"status": "crash"}); z = q.stderr
    except Exception as e: res, z = {"status": f"error {type(e).__name__}"}, ""
    # 外側の木の行は最後のもの (サブ MIP の行が先に出る)
    m = re.findall(r"PLUNGEDEEP: mode (\S+), dives (\d+), ended by nodes (\d+) depth (\d+)", z); a = re.findall(r"PLUNGEDEEP arms.*", z)
    inc = [(x, int(n)) for x, n in re.findall(r"^MIP: new incumbent (\S+) at node (\d+)", z, re.M)]
    r = {"arm": ARM, "problem": p, "status": res.get("status"), "nodes": res.get("nodes"), "obj": res.get("objective"), "bound": res.get("bound"), "fst": res.get("first_solution_time"), "time": res.get("time"),
         "dives": [int(x) for x in m[-1][1:]] if m else None, "noinc": sum(int(x) for x in re.findall(r"noinc (\d+)", a[-1])) if a else None, "inc": inc[:40]}
    with open(OUT, "a") as f: f.write(json.dumps(r) + "\n")
with ThreadPoolExecutor(4) as ex: list(ex.map(one, LIST.read_text().split()))
