"""P58 と 240 問で、`i` を付けた丸めが実際に走る問題を 1T で数える (根まで。丸めが終わるか、根の解探しが終わったら止める):
python3 count.py 作業木 出力.jsonl 秒 並列 [問題,...]。並列に回すので秒は比べない"""
import json, os, re, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]; WT = Path(sys.argv[1]).resolve(); OUT = Path(sys.argv[2]); TL = sys.argv[3]
P58 = json.load(open(MAIN / "analysis/lcggain_20261208/p58.json")); ALL = json.load(open(MAIN / "analysis/rel240e_20261218/problems.json"))["all"]
names = sys.argv[5].split(",") if len(sys.argv) > 5 else sorted(set(P58) | set(ALL))
done = {json.loads(l)["problem"] for l in open(OUT)} if OUT.exists() else set()
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | {"OPENBLAS_NUM_THREADS": "1", "PYTHONPATH": str(WT / "python"), "ENOMOTO_MIP_LOG": "1", "ENOMOTO_T_MIP_SEED": "1", "ENOMOTO_MIP_CENTRALLS": "sadcbtreni"}
lock = threading.Lock()
def one(p):
    if p in done: return
    pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(MAIN / f".miplib_cache/{p}.mps"), "--time-limit", TL, "--threads", "1"], env=env, cwd="/", stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, errors="replace")
    tm = threading.Timer(float(TL) + 60, pr.kill); tm.start(); t0 = time.time(); ran = False; r = {"problem": p, "p58": p in P58, "in240": p in ALL, "end": "exit", "inc": None}
    for l in pr.stderr:
        if m := re.search(r"new incumbent (\S+) at node \d+ \(([\d.]+)s\) \[(.*?)\]", l): r["inc"] = r["inc"] or [m[1], float(m[2]), m[3]]
        if m := re.search(r"interior rounding: skipped \((.*)\)", l): r["skip"] = m[1]
        if m := re.search(r"CENTRALLS b: IPM work ([\d.]+) of", l): ran = True; r["ipm"] = float(m[1])
        if "CENTRALLS e: ran" in l: r["early"] = float(re.search(r"work ([\d.]+)", l)[1]); r["had_ipm"] = ran
        if ran and (m := re.search(r"interior rounding: (\d+) rounded points tried, found (\w+)", l)): r.update(ran=True, points=int(m[1]), found=m[2] == "true", end="rounded"); break
        if "after root heuristics" in l: r["end"] = "root"; break
    pr.kill(); pr.wait(); tm.cancel(); r["wall"] = round(time.time() - t0, 1)
    with lock:
        with open(OUT, "a") as f: f.write(json.dumps(r) + "\n")
with ThreadPoolExecutor(int(sys.argv[4])) as ex: list(ex.map(one, names))
R = [json.loads(l) for l in open(OUT)]; print(len(R), "問、走った", sum(r.get("ran", False) for r in R), "解を出した", sum(r.get("found", False) for r in R))
