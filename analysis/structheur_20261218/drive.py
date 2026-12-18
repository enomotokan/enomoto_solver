"""問題ごとに: MPS を用意 (手元になければ一時に取る)、元の問題を分類、前処理の後を書き出して分類、一時ファイルを消す。
結果は class.jsonl に足す (途中から再開できる)。"""
import json, os, subprocess, sys, time, gzip, shutil, urllib.request
from pathlib import Path
S = Path(sys.argv[1]); WT = Path("/home/user/enomoto_solver"); CACHE = WT / ".miplib_cache"; TMP = S / "tmp"
probs = json.load(open(S / "probs.json"))["all"]
OUT = S / "class.jsonl"
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        r = json.loads(l); done.add((r["problem"], r["kind"]))
BASE = "https://miplib.zib.de/WebData/instances/"
def mps_of(p):
    f = CACHE / f"{p}.mps"
    if f.exists() and f.stat().st_size > 0: return f, False
    g = TMP / f"{p}.mps.gz"; f = TMP / f"{p}.mps"
    with urllib.request.urlopen(BASE + f"{p}.mps.gz", timeout=300) as r, open(g, "wb") as o: shutil.copyfileobj(r, o)
    with gzip.open(g, "rb") as a, open(f, "wb") as b: shutil.copyfileobj(a, b)
    g.unlink(); return f, True
def classify(p, f, kind):
    r = subprocess.run([sys.executable, "-I", str(S / "classify.py"), p, str(f), kind], capture_output=True, text=True, timeout=1800)
    l = [x for x in r.stdout.splitlines() if x.startswith("{")]
    return json.loads(l[-1]) if l else dict(problem=p, kind=kind, error=r.stderr[-300:])
for p in probs:
    if (p, "pre") in done: continue
    t0 = time.time()
    try:
        f, tmp = mps_of(p)
    except Exception as e:  # noqa: BLE001
        with open(OUT, "a") as o: o.write(json.dumps(dict(problem=p, kind="pre", error="fetch " + str(e)[:200])) + "\n")
        continue
    rec = []
    if (p, "orig") not in done: rec.append(classify(p, f, "orig"))
    d = TMP / f"{p}.pre.mps"
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED3=str(d), ENOMOTO_MIP_DEBUG_STOP_PRESOLVED="1", ENOMOTO_MIP_THREADS="1", OPENBLAS_NUM_THREADS="1")
    try:
        r = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(f), "--time-limit", "900", "--threads", "1"],
                           cwd=WT, env=env, capture_output=True, text=True, timeout=1200)
        pt = [l for l in r.stderr.splitlines() if "presolve finished in" in l]
    except subprocess.TimeoutExpired:
        pt = ["timeout"]
    if d.exists() and d.stat().st_size > 0:
        x = classify(p, d, "pre"); x["presolve"] = pt[-1][:120] if pt else ""; rec.append(x); d.unlink()
    else:
        rec.append(dict(problem=p, kind="pre", error="no dump " + (pt[-1][:120] if pt else "")))
    if tmp: f.unlink()
    with open(OUT, "a") as o:
        for x in rec: o.write(json.dumps(x, ensure_ascii=False) + "\n")
    print(p, round(time.time() - t0, 1), flush=True)
