"""発動の数えだけ (道筋は切のまま): python3 dry.py 結果.jsonl 作業木 MPS の置き場 上限秒 種 問題,...|p58|coll 同時の数 [PRICE_DROP の値 (既定 0)]
時間は比べない (同時に回すので)。続きから回る。数えの順は DROP_WATCH_DIAG: [発動 本体, 仕上げ, 数えだけ 本体の手間・進み・両方, 仕上げの手間・進み・両方]"""
import json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
T = os.environ.get("DRY_THREADS", "1")  # スレッド数
D = Path(__file__).resolve().parent
OUT, WT, INST, TL, SEED, W, PD = Path(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5], int(sys.argv[7]), (sys.argv + ["0"] * 9)[8]
def coll():
    d = json.loads((D / "coll/pick.json").read_text())
    f = lambda x: [z for y in (x.values() if isinstance(x, dict) else x) for z in f(y)] if isinstance(x, (dict, list)) else [x] if isinstance(x, str) else []
    return f(d)
P = {"p58": lambda: json.loads((D.parents[1] / "analysis/lcggain_20261208/p58.json").read_text()), "coll": coll}.get(sys.argv[6], lambda: sys.argv[6].split(","))()
done = {r["problem"] for r in map(json.loads, open(OUT))} if OUT.exists() else set()
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=WT + "/python", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_THREADS=T, ENOMOTO_T_MIP_SEED=SEED, ENOMOTO_T_PRICE_DROP=PD, ENOMOTO_DEBUG_PRICE_DROP_DRY="1")
def run(p):
    if p in done: return
    pr = subprocess.run([sys.executable, WT + "/scripts/run_miplib_benchmark.py", "--worker-ours", f"{INST}/{p}.mps.gz", "--time-limit", TL, "--threads", T], env=env, capture_output=True, text=True, cwd="/")
    res = next((json.loads(l) for l in reversed(pr.stdout.strip().splitlines()) if l.startswith("{")), {"status": "crash", "rc": pr.returncode})
    num = lambda pat: (lambda m: m and [int(x) for x in re.findall(r"\d+", m.group(0))])(re.search(pat, pr.stderr))
    r = {"problem": p, "seed": int(SEED), "arm": PD, "fired": num(r"PRICEDROP fired: .*"), "pd": num(r"PRICEDROP: .*"), "it": num(r"RANGECHK: dual simplex iterations \d+ \(polish calls \d+, polish iterations \d+"), **{x: res.get(x) for x in ("status", "objective", "bound", "nodes", "time")}}
    with open(OUT, "a") as f: f.write(json.dumps(r) + "\n")
    print(p, r["status"], r["fired"], flush=True)
with ThreadPoolExecutor(W) as ex: list(ex.map(run, P))
