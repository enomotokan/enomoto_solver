"""根の強分枝の共通の締め → カットの作り直しの診断 (src/mip/sbcut.rs) の走。python3 run.py 並べる本数 出力 秒 [問題,.. [腕の文字 [打ち切り値 inc|ub の並び]]]
手間の時計 (ticks) で比べるので並べて回してよい (秒は目安)。版は環境変数 WT (既定 /home/user/es_g5c)。"""
import gzip, json, os, re, subprocess, sys, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; M = D.parents[1]; WT = os.environ.get("WT", "/home/user/es_g5c"); L = threading.Lock()
C15 = "neos-5107597-kakapo brazil3 thor50dday nursesched-medium-hint03 lotsize neos-3024952-loue netdiversion germanrr physiciansched3-3 50v-10 uccase9 neos-5195221-niemur sing326 dano3_5 radiationm40-10-02".split()
T8 = "glass4 neos-4954672-berkel map10 traininstance2 csched008 reblock115 sct2 radiationm18-12-05 traininstance6".split()
SOLU = {l.split()[1]: float(l.split()[2]) for l in open(M / "scripts/miplib2017-v31.solu") if len(l.split()) > 2 and l.split()[0] in ("=opt=", "=best=")}
OUT, TL = D / sys.argv[2], sys.argv[3]; P = sys.argv[4].split(",") if len(sys.argv) > 4 and sys.argv[4] else C15 + T8
ARMS = sys.argv[5] if len(sys.argv) > 5 else "abct"; UB = sys.argv[6].split(",") if len(sys.argv) > 6 else ["inc", "ub"]
done = {(r["problem"], r["arm"], r["ub"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set(); (D / "logs").mkdir(exist_ok=True)
F = r"(-?[\d.]+e[+-]?\d+|inf|NaN|-?[\d.]+)"
def one(j):
    p, a, u = j; e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    e.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=f"{WT}/python", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_DIAG_SBCUT=a)
    if u == "ub": e["ENOMOTO_MIP_DIAG_SBCUT_UB"] = repr(SOLU[p])
    try: t = subprocess.run([sys.executable, f"{WT}/scripts/run_miplib_benchmark.py", "--worker-ours", str(M / ".miplib_cache" / f"{p}.mps"), "--time-limit", TL, "--threads", "1"], env=e, capture_output=True, text=True, errors="replace", timeout=float(TL) * 1.5 + 120, cwd="/").stderr
    except subprocess.TimeoutExpired as x: t = (x.stderr or b"").decode(errors="replace") + "\nTIMEOUT"
    with gzip.open(D / f"logs/{OUT.stem}_{p}_{a}_{u}.log.gz", "wt") as g: g.write(t)
    r = {"problem": p, "arm": a, "ub": u, "best": SOLU.get(p), "steps": [], "tree": [], "rootlp": None, "start": None, "end": None}
    for l in t.splitlines():
        if l.startswith("SBCUT start"): r["start"] = {k: float(v) for k, v in re.findall(r"(rc|budget|z|ub|inc|sense|rows|frac|secs) " + F, l)}
        elif l.startswith("SBCUT end"): r["end"] = l.split("why ")[1]
        elif m := re.match(rf"SBCUT step (\d+) (sb|cut) work {F} sbwork {F} z {F} -> {F} tight \((\d+), (\d+), (\d+)\)(.*)", l):
            r["steps"].append(dict(round=int(m[1]), kind=m[2], work=float(m[3]), sbwork=float(m[4]), z0=float(m[5]), z1=float(m[6]), tight=[int(m[k]) for k in (7, 8, 9)], info=m[10].strip()))
        elif m := re.match(rf"SBCUT tree work {F} lb {F} nodes (\d+) open (\d+)", l): r["tree"].append([float(m[1]), float(m[2]), int(m[3]), int(m[4])])
        elif (m := re.match(rf"MIP: root LP {F} \(", l)) and r["rootlp"] is None: r["rootlp"] = float(m[1])
        elif l.startswith("SBCUT step"): r["steps"].append({"raw": l})
    r["tail"] = [] if r["end"] else t.splitlines()[-3:]
    with L, open(OUT, "a") as g: g.write(json.dumps(r) + "\n")
    print(p, a, u, r["end"], r["steps"][-1].get("z1") if r["steps"] else None, flush=True)
with ThreadPoolExecutor(int(sys.argv[1])) as ex: list(ex.map(one, [j for p in P for u in UB for a in ARMS if (j := (p, a, u)) not in done and (u == "inc" or p in SOLU)]))
