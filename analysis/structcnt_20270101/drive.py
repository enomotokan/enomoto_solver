"""256 問を回す: python3 drive.py <置く所> <並列> <LP の秒> <構造ごとの秒> → bound.jsonl・detect.jsonl (<置く所> の中。区切りごとに写す)。再開できる"""
import csv, gzip, json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; W = D.parents[1]; S = Path(sys.argv[1]); N, TL, SEC = int(sys.argv[2]), sys.argv[3], sys.argv[4]
P = json.load(open(W / "analysis/structheur_20261218/probs.json"))["all"]; solu = json.load(open(W / "analysis/rel240g_20261228/solu.json"))
EX = {"10teams": 924, "air03": 340160, "beavma": 375285, "blend2": 7.598985, "dcmulti": 188182, "fiber": 405935.18, "flugpl": 1201500, "gr4x6": 202.35, "gt2": 21166, "khb05250": 106940226, "misc07": 2810, "noswot": -41, "p0201": 7615, "qiu": -132.873137, "qnet1": 16029.692681, "rout": 1077.56}
ub = {}
for r in csv.DictReader(open(W / "analysis/rel240g_20261228/img_runs.csv")):
    if r["threads"] == "4" and r["order"] == "orig" and r["solver"] == "ours" and float(r["gap"]) == 1e-4 and r["objective"] not in ("", "inf", "-inf", "None", "nan"): ub[r["problem"]] = float(r["objective"])
def pre():
    return {r["problem"]: r for r in map(json.loads, open(S / "pre2.jsonl"))} if (S / "pre2.jsonl").exists() else {}
def sense(p):
    with gzip.open(S / "mps" / f"{p}.mps.gz", "rt", errors="replace") as f:
        for _, l in zip(range(60), f):
            if l.split()[:1] and l.split()[-1].upper() in ("MAX", "MAXIMIZE") : return -1
            if l.startswith("COLUMNS"): break
    return 1
def go(r):
    p = r["problem"]; f = S / "pre" / f"{p}.mps"; g = sense(p); o = EX.get(p, (solu.get(p) or {}).get("value")); u = ub.get(p, o if p in EX else None); off = r["offset"] or 0
    if r["src"] == "highs": off = 0    # 目的の定数は MPS の中
    q = subprocess.run([sys.executable, str(D / "detect.py"), str(f)], capture_output=True, text=True); l = q.stdout.strip() or json.dumps(dict(problem=p, err=q.stderr[-300:]))
    det = l
    if o is None: open(S / "detect.jsonl", "a").write(det + "\n"); return
    try: q = subprocess.run([sys.executable, "-W", "ignore", str(D / "bound.py"), str(f), repr(g * o - off), repr(g * u - off) if u is not None else "nan", "-", TL, SEC], capture_output=True, text=True, timeout=1500); l = q.stdout; e = q.stderr[-300:]
    except subprocess.TimeoutExpired as x: l = (x.stdout or b"").decode(); e = "timeout"
    if e: l += json.dumps(dict(problem=p, st="ERR", err=e)) + "\n"
    open(S / "bound.jsonl", "a").write(l); open(S / "detect.jsonl", "a").write(det + "\n")
os.environ["OPENBLAS_NUM_THREADS"] = "1"; os.environ["OMP_NUM_THREADS"] = "1"
bd = {json.loads(l)["problem"] for l in open(S / "bound.jsonl")} if (S / "bound.jsonl").exists() else set()
done = {json.loads(l)["problem"] for l in open(S / "detect.jsonl")} if (S / "detect.jsonl").exists() else set(); done = {p for p in done if p in bd or p not in EX and (solu.get(p) or {}).get("value") is None}
with ThreadPoolExecutor(N) as ex:
    while True:
        a = pre()
        for p, r in a.items():
            if p not in done and r["src"] != "none": done.add(p); ex.submit(go, r)
        if len(a) >= len(P): break
        time.sleep(5)
