"""クリーク行の拡張で、含まれる行の割合・拡張の秒・上限に着く問題を数える (前処理だけ、根の前で止める、1T・種 1・上限 600 秒)。
python3 count.py 並べる本数 [COVERED の値 (既定 n) [出力の名 [問題 ..]]]。問題を省くと P58 + prespeed_20261224 の重い 30 問。版は環境変数 WT。
lines: 時刻と CLQEXT_COVERED の行を除いた MIP のログの指紋、hash: 縮約の結果の指紋。"""
import hashlib, json, os, re, subprocess, sys, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; A = D.parent; M = A.parent; WT = os.environ.get("WT", "/home/user/es_g5b"); L = threading.Lock()
VAL = sys.argv[2] if len(sys.argv) > 2 else "n"; OUT = D / (sys.argv[3] if len(sys.argv) > 3 else "count_n.jsonl")
P58 = json.load(open(A / "lcggain_20261208/p58.json")); H30 = [json.loads(l)["problem"] for l in open(A / "prespeed_20261224/res_h_p3.jsonl")]
P = sys.argv[4:] or H30 + [p for p in P58 if p not in H30]; done = {json.loads(l)["problem"] for l in open(OUT)} if OUT.exists() else set()
TIME = re.compile(r"\d+\.\d+ ?m?s\b|secs [\d.]+|_secs [\d.]+|\bt=[\d.]+ms|(?:expected|time left) Some\([\d.e+-]+\)")
def run(p):
    f = M / ".miplib_cache" / f"{p}.mps"; assert f.exists(), p
    e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    e.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=f"{WT}/python", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_DEBUG_PRETIME="stop", ENOMOTO_DEBUG_PRESOLVE_HASH="1")
    if VAL != "0": e["ENOMOTO_MIP_CLQEXT_COVERED"] = VAL
    try: t = subprocess.run([sys.executable, f"{WT}/scripts/run_miplib_benchmark.py", "--worker-ours", str(f), "--time-limit", "600", "--threads", "1"], env=e, capture_output=True, text=True, errors="replace", timeout=1500, cwd="/").stderr
    except subprocess.TimeoutExpired: t = "TIMEOUT"
    r = {"problem": p, "heavy": p in H30, "p58": p in P58, "covered": VAL, "cov": [], "ext": []}
    for m in re.finditer(r"CLQEXT_COVERED: clique rows (\d+) covered (\d+) \(.*anyway (\d+)\); after the cap (\d+) covered (\d+); extension ([\d.]+)s, of covered rows ([\d.]+)s; total ([\d.]+)s, capped (\w+)", t):
        r["cov"].append([int(x) for x in m.groups()[:5]] + [float(x) for x in m.groups()[5:8]] + [m[9] == "true"])
    for m in re.finditer(r"clique extension: (\d+) rows extended, (\d+) nonzeros added.* (\d+) dominated.*?([\d.]+)s\)", t): r["ext"].append([int(x) for x in m.groups()[:3]] + [float(m[4])])
    m = re.search(r"^PRETIME total=([\d.]+)", t, re.M); r["pre"] = float(m[1]) if m else None
    r["hash"] = hashlib.md5("\n".join(TIME.sub("T", x) for x in t.splitlines() if "HASH" in x).encode()).hexdigest()
    r["lines"] = hashlib.md5("\n".join(TIME.sub("T", x) for x in t.splitlines() if x.startswith("MIP") and "memcap" not in x.lower() and "CLQEXT_COVERED" not in x).encode()).hexdigest()
    with L, open(OUT, "a") as g: g.write(json.dumps(r) + "\n")
    print(p, r["pre"], r["cov"], flush=True)
with ThreadPoolExecutor(int(sys.argv[1])) as ex: list(ex.map(run, [p for p in P if p not in done]))
