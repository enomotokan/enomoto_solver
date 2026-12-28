"""contlp (Local-MIP の整数を固定した LP) と「重い求解」の印 (LPSCALE_ARMED) の数え。diag.patch を当てた版で流し、stderr の CONTLPST・CONTLPIMP・ARMSEE・LPERR_REAL を数える。
python3 count.py <版の python> <出力.jsonl> <スレッド> <秒> <並走>  (既定の求解。印の立て方は環境変数 ENOMOTO_MIP_LPSCALE_CANCEL をそのまま渡す)"""
import json, os, re, subprocess, sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
W = Path(__file__).resolve().parents[2]; V, OUT, TH, TL, N = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], int(sys.argv[5])
p58 = [p for p in dict.fromkeys(x[0] for x in json.load(open(W / "analysis/infeas_20261224/jobs_p58_t1_s1.json"))) if (W / ".miplib_cache" / (p + ".mps")).exists()]
rest = [j[1] for j in json.load(open(W / "analysis/lpguardcheck_20261227/jobs_1t.json"))["jobs"] if j[0] == "mip240" and j[1] not in p58]
def cont(p):
    """連続の列があるか (MARKER の外の列、BV でない)"""
    i = False; s = ""
    for l in open(W / ".miplib_cache" / (p + ".mps"), encoding="latin-1"):
        if l[:1] not in " \t*\n": s = l.split()[0]
        elif s == "COLUMNS":
            if "'MARKER'" in l: i = "INTORG" in l
            elif not i: return True
        if s in ("RHS", "BOUNDS"): return False
    return False
jobs = p58 + [p for p in rest if cont(p)][::2]
done = {json.loads(l)["p"] for l in open(OUT)} if os.path.exists(OUT) else set()
def f(p):
    e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_") or k == "ENOMOTO_MIP_LPSCALE_CANCEL"}; e.update(PYTHONPATH=V, ENOMOTO_MIP_THREADS=TH, OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1")
    r = subprocess.run([sys.executable, str(W / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(W / ".miplib_cache" / (p + ".mps")), "--time-limit", TL, "--threads", TH], env=e, cwd="/", capture_output=True, text=True, errors="replace")
    o = [l for l in r.stdout.splitlines() if l.startswith("{")]; d = json.loads(o[-1]) if o else {"status": "crash", "rc": r.returncode}; E = r.stderr.splitlines()
    st = Counter(l.split()[1] + ("" if l.split()[1] != "TimeLimit" else "@0" if l.endswith("left_ms 0") else "@+") for l in E if l.startswith("CONTLPST"))
    imp = Counter(re.sub(r" z .*", "", l) for l in E if l.startswith("CONTLPIMP"))
    arm = Counter(("cancelled" if "cancelled true" in l else "real") if "st Error" in l else "heavy" for l in E if l.startswith("ARMSEE"))
    kind = lambda l: (("cancelled" if "cancelled true" in l else "real") if "st Error" in l else "heavy")
    k = next((i for i, l in enumerate(E) if l.startswith("ARMSEE")), None)
    first = None if k is None else kind(E[k]) + (" root_after" if any("MIP: root LP " in x for x in E[:k]) else " before_root")
    return {"p": p, "p58": p in p58, "th": TH, "status": d.get("status"), "obj": d.get("objective"), "nodes": d.get("nodes"), "time": d.get("time"), "contlp": st, "imp": imp, "arm": arm, "first": first, "real": [l for l in E if l.startswith("LPERR_REAL")][:5], "nreal": sum(l.startswith("LPERR_REAL") for l in E)}
print(len(jobs), "問", flush=True)
with open(OUT, "a") as g, ThreadPoolExecutor(N) as ex:
    for r in ex.map(f, [p for p in jobs if p not in done and (len(sys.argv) < 7 or p in sys.argv[6:])]): g.write(json.dumps(r, ensure_ascii=False) + "\n"); g.flush()
