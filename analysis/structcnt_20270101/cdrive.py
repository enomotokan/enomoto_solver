"""C を回す (README 4 節): python3 cdrive.py <置く所>。出発の解 (4T・300 秒・直列) を全部作ってから、探索と参考の走 (1T・60 秒) を 2 本並びで"""
import gzip, json, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
S = Path(sys.argv[1]); D = Path(__file__).resolve().parent; W = D.parents[1]; C = S / "c"; C.mkdir(exist_ok=True)
L = "neos-848589 neos-3754480-nidda neos-5093327-huahum map10 map16715-04 mad rmatr200-p5 supportcase12 b1c1s1 neos-5188808-nattai neos-4338804-snowy lotsize neos-4954672-berkel neos-3402294-bobin milo-v12-6-r2-40-1 gmu-35-50 supportcase42 neos-1171737 seymour peg-solitaire-a3 cmflsp50-24-8-8 cvs16r128-89 50v-10 comp21-2idx neos-4387871-tavua supportcase40".split()
E = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; E.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1")
def run(a, tl, env=E):
    try: q = subprocess.run([sys.executable, "-W", "ignore", *map(str, a)], capture_output=True, text=True, timeout=tl, env=env)
    except subprocess.TimeoutExpired: return dict(err="timeout")
    l = [x for x in q.stdout.splitlines() if x.startswith("{")]; return json.loads(l[-1]) if l else dict(err=q.stderr[-300:])
def put(f, r): open(S / f, "a").write(json.dumps(r, ensure_ascii=False) + "\n")
done = lambda f: {json.loads(l)["problem"] for l in open(S / f)} if (S / f).exists() else set()
have = done("csol.jsonl")
for p in L:
    m = C / f"{p}.mps"
    if not m.exists(): m.write_bytes(gzip.open(S / "mps" / f"{p}.mps.gz").read())
    if p not in have: put("csol.jsonl", dict(run([D / "sol.py", m, C / f"{p}.x", 300, 4], 700), problem=p))
def go(a):
    p, k = a; x = C / f"{p}.x"
    if not x.exists(): put(k, dict(problem=p, err="出発の解なし")); return
    if k == "csearch2.jsonl": r = run([D / "csearch.py", C / f"{p}.mps", x, 60, p], 400)
    else: r = run([D / "sol.py", C / f"{p}.mps", C / f"{p}.ref.x", 60, 1], 300, dict(E, ENOMOTO_MIP_START_FILE=str(x), ENOMOTO_MIP_NO_PRESOLVE="1"))
    put(k, dict(r, problem=p))
with ThreadPoolExecutor(2) as ex: list(ex.map(go, [(p, k) for k in ("csearch2.jsonl", "cref2.jsonl") for p in L if p not in done(k)]))
(S / "c2.done").write_text("ok")
