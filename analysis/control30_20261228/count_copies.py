"""写しの構造 (copies.py) を P58・240 問・control の仲間で数える: python3 count_copies.py。3 本並列、続きから回る。集計は sum"""
import json, subprocess, sys, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; M = D.parents[1]; T = Path("/tmp/claude-0/s/787853446234/scratchpad/cnt"); T.mkdir(exist_ok=True); OUT = D / "copies.jsonl"
sys.path.insert(0, str(M / "scripts")); import run_miplib_benchmark as rb  # noqa: E402
q = json.load(open(D / "../rel240g_20261228/problems.json"))["all"]; p58 = json.load(open(D / "../ticksec_20261225/p58.json")); C = ["control30-3-2-3", "control20-5-10-5", "control30-5-10-4"]  # 最後の 2 つは collection の仲間 (名前から。取れなければ err)
R = [json.loads(l) for l in open(OUT)] if OUT.exists() else []
if sys.argv[1:] == ["sum"]:
    print(len(R), "問、失敗", [r["p"] for r in R if "err" in r]); K = ("eq", "le", "one")
    for r in R:
        if any(r.get(k) for k in K): print(r["p"], "P58" * r["p58"], "q240" * r["q240"], {k: r[k] for t in K for k in (t, t + "_multi", t + "_max")})
    sys.exit()
done = {r["p"] for r in R}; L = threading.Lock()
def one(p):
    here = M / ".miplib_cache" / f"{p}.mps"; src = here; r = dict(p=p, p58=p in p58, q240=p in q)
    try:
        if not here.exists(): src = rb.fetch(p, T)
        x = subprocess.run([sys.executable, str(D / "copies.py"), str(src)], capture_output=True, text=True, timeout=900); r = {**json.loads(x.stdout), **r} if x.returncode == 0 else dict(r, err=x.stderr[-200:])
    except Exception as e: r["err"] = str(e)[:200]
    if src != here: Path(src).unlink(missing_ok=True)
    with L: open(OUT, "a").write(json.dumps(r) + "\n")
with ThreadPoolExecutor(3) as ex: list(ex.map(one, [p for p in dict.fromkeys(C + p58 + q) if p not in done]))
