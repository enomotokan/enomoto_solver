"""母集団を名前の sha256 の順に、並べ替え q3 で今の既定で解く (選ぶだけ、並列 NP)。README 1 節。python3 scan.py 並列数"""
import collections, hashlib, json, os, re, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; M = D.parents[1]; W = Path("/home/user/es_b"); T = Path("/tmp/claude-0/s/787853446234/scratchpad/scan"); T.mkdir(exist_ok=True); OUT = D / "scan.jsonl"; WANT = 60
sys.path.insert(0, str(M / "scripts")); import run_miplib_benchmark as rb  # noqa: E402
P58 = {j[0].split("__")[0] for j in json.load(open(M / "analysis/frac_20261226/jobs_oq_t1.json"))}
fam = lambda p: p if re.match(r"(neos|ns|supportcase)[-\d]", p) else (re.match(r"[A-Za-z]+", p) or re.match(".*", p)).group(0)
KIN = {fam(p) for p in P58} | {"h"}
ALL = sorted({j[0] for j in json.load(open(M / "analysis/objub_20261226/jobs_kscan.json"))} - P58, key=lambda p: hashlib.sha256(p.encode()).hexdigest()); POP = [p for p in ALL if fam(p) not in KIN]
R = {r["p"]: r for r in map(json.loads, open(OUT))} if OUT.exists() else {}
def chosen():
    """先頭から続けて結果のそろった所まで見て、採る問題"""
    k = collections.Counter(); o = []
    for p in POP:
        if p not in R or len(o) == WANT: break
        x = R[p]
        if x["status"] == "optimal" and 2 <= x["time"] <= 60 and k[fam(p)] < 2: k[fam(p)] += 1; o.append(p)
    return o
LK = threading.Lock(); stop = False
def go(p):
    global stop
    if stop or p in R: return
    here = M / ".miplib_cache" / f"{p}.mps"; x = {"status": "fetch_error"}; src = None; dst = T / f"q3_{p}.mps"
    try:
        src = here if here.exists() else rb.fetch(p, T)
        t = T / "in" / p; t.mkdir(parents=True, exist_ok=True); ln = t / f"{p}.mps"; ln.unlink(missing_ok=True); ln.symlink_to(src)
        subprocess.run([sys.executable, "-I", str(M / "analysis/frac_20261226/permute_mps.py"), str(ln), str(dst), "3"], check=True)
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(W / "python"), ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1")
        r = subprocess.run([sys.executable, str(W / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(dst), "--time-limit", "60", "--threads", "1"], env=env, cwd="/", capture_output=True, text=True, timeout=600)
        js = [l for l in r.stdout.splitlines() if l.startswith("{")]; x = json.loads(js[-1]) if js else {"status": "crash", "err": r.stderr[-300:]}
    except subprocess.TimeoutExpired: x = {"status": "hang"}
    except Exception as e: x["err"] = repr(e)[:300]
    dst.unlink(missing_ok=True)
    if src is not None and src != here: src.unlink(missing_ok=True)
    with LK:
        R[p] = dict(p=p, status=x.get("status"), time=x.get("time"), nodes=x.get("nodes"), obj=x.get("objective"), err=x.get("err")); open(OUT, "a").write(json.dumps(R[p]) + "\n"); c = chosen()
        print(time.strftime("%H:%M:%S"), p, x.get("status"), x.get("nodes"), x.get("time"), "採った", len(c), "見た", len(R), flush=True)
        if len(c) >= WANT: stop = True
print("母集団", len(ALL), "仲間を外して", len(POP), flush=True)
with ThreadPoolExecutor(int(sys.argv[1])) as ex: list(ex.map(go, POP))
c = chosen(); print("end", len(c)); json.dump(c, open(D / "problems.json", "w"), indent=0)
