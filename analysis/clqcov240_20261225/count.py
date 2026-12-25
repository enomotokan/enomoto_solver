"""clqcov240 (HEAD5 12-25 21:26): 既定の ENOMOTO_MIP_CLQEXT_COVERED=1 (含まれるクリーク行を拡張せずに消す) と =0 (前の形) で、
クリーク行の拡張の数え (拡張した行・足した非零・消した行) に差が出る問題を挙げる。analysis/clqcover_20261224/count.py の写しで、次を変えた:
- 問題は sidebyside_20261224 の 240 問 + P58 のうちそこに無い 16 問。直列 (1 本ずつ)、=1 と =0 を問題ごとに続けて回す (先に回す方は番号の偶奇で入れ替える)。
- 前処理だけ (ENOMOTO_MIP_DEBUG_PRETIME=stop で根の前で止める)、1T・種 1・上限 600 秒。
python3 count.py [出力 (既定 count.jsonl)]。版は環境変数 WT (既定 /home/user/es_head)。続きから回る。
行: ext = 「clique extension:」の行ごとに [拡張した行, 足した非零, 固定した列, 重複で消した行, 支配で消した行, 秒]、cov = CLQEXT_COVERED の行 (=1 だけ)、
pre = 前処理の秒、hash = 縮約の結果の指紋、lines = 時刻と CLQEXT_COVERED の行を除いた MIP のログの指紋。"""
import hashlib, json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; A = D.parent; M = A.parent; WT = os.environ.get("WT", "/home/user/es_head")
OUT = D / (sys.argv[1] if len(sys.argv) > 1 else "count.jsonl")
ALL = json.load(open(A / "sidebyside_20261224/problems.json"))["all"]; P58 = json.load(open(A / "lcggain_20261208/p58.json"))
P = ALL + [p for p in P58 if p not in ALL]
done = {(r["problem"], r["covered"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
SRC = subprocess.run(["git", "-C", WT, "rev-parse", "--short=10", "HEAD"], capture_output=True, text=True).stdout.strip()
TIME = re.compile(r"\d+\.\d+ ?m?s\b|secs [\d.]+|_secs [\d.]+|\bt=[\d.]+ms|(?:expected|time left) Some\([\d.e+-]+\)")
EXT = re.compile(r"clique extension: (\d+) rows extended, (\d+) nonzeros added, (\d+) columns fixed, (\d+) duplicate and (\d+) dominated rows removed \(\d+ edges, ([\d.]+)s\)(.*)")
COV = re.compile(r"CLQEXT_COVERED: clique rows (\d+) covered (\d+) \(.*anyway (\d+)\); after the cap (\d+) covered (\d+); extension ([\d.]+)s, of covered rows ([\d.]+)s; total ([\d.]+)s, capped (\w+)")
def run(p, val):
    f = M / ".miplib_cache" / f"{p}.mps"; assert f.exists(), p
    e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    e.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=f"{WT}/python", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_LOG="1",
             ENOMOTO_MIP_DEBUG_PRETIME="stop", ENOMOTO_DEBUG_PRESOLVE_HASH="1", ENOMOTO_MIP_CLQEXT_COVERED=val)
    t0 = time.time()
    try: t = subprocess.run([sys.executable, f"{WT}/scripts/run_miplib_benchmark.py", "--worker-ours", str(f), "--time-limit", "600", "--threads", "1"],
                            env=e, capture_output=True, text=True, errors="replace", timeout=1500, cwd="/").stderr
    except subprocess.TimeoutExpired: t = "TIMEOUT"
    r = {"problem": p, "covered": val, "src": SRC, "p58": p in P58, "in240": p in ALL, "wall": round(time.time() - t0, 1), "cov": [], "ext": [], "ext_note": []}
    for m in COV.finditer(t): r["cov"].append([int(x) for x in m.groups()[:5]] + [float(x) for x in m.groups()[5:8]] + [m[9] == "true"])
    for m in EXT.finditer(t): r["ext"].append([int(x) for x in m.groups()[:5]] + [float(m[6])]); r["ext_note"].append(m[7].strip())
    m = re.search(r"^PRETIME total=([\d.]+)", t, re.M); r["pre"] = float(m[1]) if m else None
    r["hash"] = hashlib.md5("\n".join(TIME.sub("T", x) for x in t.splitlines() if "HASH" in x).encode()).hexdigest()
    r["lines"] = hashlib.md5("\n".join(TIME.sub("T", x) for x in t.splitlines() if x.startswith("MIP") and "memcap" not in x.lower() and "CLQEXT_COVERED" not in x).encode()).hexdigest()
    r["boot"] = open("/proc/sys/kernel/random/boot_id").read().strip()
    if t == "TIMEOUT" or r["pre"] is None: r["tail"] = t[-600:]
    with open(OUT, "a") as g: g.write(json.dumps(r) + "\n")
    print(p, val, r["pre"], r["ext"], flush=True)
for i, p in enumerate(P):
    for val in (("1", "0") if i % 2 == 0 else ("0", "1")):
        if (p, val) not in done: run(p, val)
