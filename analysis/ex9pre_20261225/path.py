"""前処理だけを試作 (ENUMCONF・PRBSHRINK) の切・入で回し、縮約の指紋とログの指紋を比べる。python3 path.py <版の置き場> <出力 jsonl> <並列> <スレッド> <秒の上限> <問題 ...>
腕: 0 = 切、0b = 切 (揺れを見る 2 回目)、c = ENUMCONF、s = PRBSHRINK、cs = 両方。vb01_pre.py (analysis/prespeed_20261224) の写し。続きから回る"""
import hashlib, json, os, re, subprocess, sys, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
V, OUT, W, T, TL, P = sys.argv[1], Path(sys.argv[2]), int(sys.argv[3]), sys.argv[4], float(sys.argv[5]), sys.argv[6:]
M = Path(__file__).resolve().parents[2]
done = {(r["problem"], r["arm"], r["threads"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
TIME = re.compile(r"\d+\.\d+ ?m?s\b|secs [\d.]+|_secs [\d.]+|\bt=[\d.]+ms|(?:expected|time left) Some\([\d.e+-]+\)"); LK = threading.Lock()
def run(j):
    p, arm = j
    if (p, arm, T) in done: return
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=V, ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_DEBUG_PRETIME="stop", ENOMOTO_DEBUG_PRESOLVE_HASH="1")
    if arm[0] == "c": env["ENOMOTO_MIP_ENUMCONF"] = "1"
    if "s" in arm: env["ENOMOTO_MIP_PRBSHRINK"] = "1"
    code = "import sys; sys.path.insert(0, sys.argv[1]); import run_miplib_benchmark as rb; from pathlib import Path; from enomoto_solver import benchmark_highs as bh; rb._read_our_model_compat(bh, Path(sys.argv[2]))[0].solve(None, False, float(sys.argv[4]), None, None, int(sys.argv[3]))"
    e = subprocess.run([sys.executable, "-c", code, str(M / "scripts"), str(M / f".miplib_cache/{p}.mps"), T, str(TL)], env=env, capture_output=True, text=True, errors="replace", cwd="/").stderr
    m = re.search(r"PRETIME total=([\d.]+)", e); md = lambda L: hashlib.md5("\n".join(L).encode()).hexdigest()[:12]
    L = [TIME.sub("T", l) for l in e.splitlines() if l.startswith("MIP") and "memcap" not in l.lower()]
    r = dict(problem=p, arm=arm, threads=T, total=float(m[1]) if m else None, hash=md([l for l in e.splitlines() if "HASH" in l]), lines=md(L), n_lines=len(L), shrink=e.count("PRBSHRINK:"),
             P=re.findall(r"PRELCG P pass (\d+): probed (\d+) .*?pwork ([\d.e+-]+);.*?enumeration ([\d.]+)s.*?units (\d+), edges (\d+), equiv (\d+)", e))
    with LK, open(OUT, "a") as f: f.write(json.dumps(r) + "\n")
with ThreadPoolExecutor(W) as ex: list(ex.map(run, [(p, a) for p in P for a in os.environ.get("ARMS", "0 cs").split()]))
