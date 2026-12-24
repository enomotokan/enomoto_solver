"""前処理だけを回して段ごと・縮約の手順ごとの秒を取る (根の前で止める、1T・種 1・上限 600 秒)。
python3 census.py <版の置き場 (python/・scripts/ がある)> <出力 jsonl> <並列の数> [問題 ...]
問題を省くと rel240f の 240 問 + neos-5157194-moruya。MPS は /home/user/mps_bench。ログは logs/<出力の名>_<問題>.err.gz (コミットしない)。続きから回る。
hash: 縮約ごとの結果の指紋 (ENOMOTO_DEBUG_PRESOLVE_HASH)、lines: 時刻を除いた MIP のログの指紋 (前後の版の道筋の一致の確かめ)"""
import gzip, hashlib, json, os, re, subprocess, sys, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; V = Path(sys.argv[1]); OUT = Path(sys.argv[2]).resolve(); W = int(sys.argv[3])
P = sys.argv[4:] or ["neos-5157194-moruya"] + json.load(open(D.parent / "rel240f_20261223/problems.json"))["all"]
done = {json.loads(l)["problem"] for l in open(OUT)} if OUT.exists() else set()
(D / "logs").mkdir(exist_ok=True); LK = threading.Lock()
TIME = re.compile(r"\d+\.\d+ ?m?s\b|secs [\d.]+|_secs [\d.]+|\bt=[\d.]+ms|(?:expected|time left) Some\([\d.e+-]+\)")
def run(p):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(V / "python"), ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_DEBUG_PRETIME="stop",
               ENOMOTO_PROF_PRESOLVE="1", ENOMOTO_DEBUG_PRESOLVE_HASH="1", ENOMOTO_DEBUG_ROWERR="1")
    try:
        e = subprocess.run([sys.executable, str(V / "scripts/run_miplib_benchmark.py"), "--worker-ours", f"/home/user/mps_bench/{p}.mps", "--time-limit", "600", "--threads", "1"],
                           env=env, capture_output=True, text=True, errors="replace", timeout=1500, cwd="/").stderr
    except subprocess.TimeoutExpired as x:
        e = (x.stderr or b"").decode(errors="replace")
    with gzip.open(D / f"logs/{OUT.stem}_{p}.err.gz", "wt") as f: f.write(e)
    m = re.search(r"^PRETIME total=([\d.]+).*", e, re.M); st = {}; steps = {}
    if m:
        for k, v in re.findall(r" ([a-z_0-9@]+)=([\d.]+)/", m[0]): st[k] = float(v)
    for k, v in re.findall(r"^ +PROF_PRESOLVE (\S.*?) +([\d.]+)ms", e, re.M): steps[k] = round(steps.get(k, 0) + float(v) / 1e3, 4)
    h = re.findall(r"^.*HASH.*$", e, re.M); lines = [TIME.sub("T", l) for l in e.splitlines() if l.startswith("MIP") and "memcap" not in l.lower()]
    r = dict(problem=p, total=float(m[1]) if m else None, stages=st, reduce_steps=steps, nhash=len(h), hash=hashlib.md5("\n".join(TIME.sub("T", x) for x in h).encode()).hexdigest(),
             lines=hashlib.md5("\n".join(lines).encode()).hexdigest(), pretime=m[0] if m else None)
    with LK, open(OUT, "a") as f: f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(p, r["total"], flush=True)
with ThreadPoolExecutor(W) as ex: list(ex.map(run, [p for p in P if p not in done]))
print("CENSUSDONE")
