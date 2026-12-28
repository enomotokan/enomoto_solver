"""NESTHS=nrpek の確かめ: python3 run.py a|b [--mins=100] (a = doon 600 秒 × 5 並び、b = 18 問 300 秒 × 2 並び)。続きから回る → res.jsonl。ログは LOGS (リポジトリの外)"""
import atexit, json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; M = D.parents[1]; W = Path("/home/user/es_b"); LOGS = Path("/tmp/claude-0/s/787853446234/scratchpad/nest"); LOGS.mkdir(exist_ok=True); O = D / "res.jsonl"
sys.path.insert(0, str(M / "scripts")); import run_miplib_benchmark as rb  # noqa: E402
P18 = "bab2 neos-3402454-bohle ns1644855 supportcase19 supportcase22 cryptanalysiskb128n5obj14 bab6 neos859080 triptim1 neos-2746589-doon bnatt500 peg-solitaire-a3 neos-1354092 fhnw-binpack4-4 ns1952667 cryptanalysiskb128n5obj16 neos-3988577-wolgan app1-2".split()
part = sys.argv[1]; mins = float(next((a[7:] for a in sys.argv if a.startswith("--mins=")), 100)); T0 = time.time()
if part == "fetch":
    for p in P18: print(p, rb.fetch(p, M / ".miplib_cache"), flush=True)
    sys.exit()
U = [("neos-2746589-doon", q, 600) for q in (0, 2, 3, 4, 5)] if part == "a" else [(p, q, 300) for p in P18 for q in (0, 2)]
done = {(r["p"], r["q"], r["tl"], r["h"]) for r in map(json.loads, open(O))} if O.exists() else set()
MARK = M / ".git/measuring"
if MARK.exists(): sys.exit("ほかの計測中")
MARK.write_text(f"pid {os.getpid()}\nwhat nestperm {part}\n"); atexit.register(lambda: MARK.unlink(missing_ok=True))
for i, (p, q, tl) in enumerate(U):
    hs = [h for h in (("0", "nrpek") if i % 2 == 0 else ("nrpek", "0")) if (p, q, tl, h) not in done]
    if not hs: continue
    if time.time() - T0 > mins * 60: print("### 区切り"); break
    mps = src = Path(rb.fetch(p, M / ".miplib_cache"))
    if q: mps = LOGS / f"{p}__q{q}.mps"; subprocess.run([sys.executable, "-I", str(D.parent / "frac_20261226/permute_mps.py"), str(src), str(mps), str(q)], check=True)
    for h in hs:
        env = {a: b for a, b in os.environ.items() if not a.startswith("ENOMOTO_")}; env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(W / "python"), ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1")
        if h != "0": env["ENOMOTO_MIP_NESTHS"] = h
        if q: env["ENOMOTO_MIP_REORDER"] = "0"
        log = LOGS / f"{p}_q{q}_{tl}_{h}.log"; t = time.time()
        with open(log, "w") as f:
            try: x = subprocess.run([sys.executable, str(D.parent / "rel240g_20261228/worker.py"), "ours", str(mps), str(tl), "4", "1e-4"], cwd="/", env=env, stdout=subprocess.PIPE, stderr=f, text=True, timeout=tl + 300); rc, out = x.returncode, x.stdout
            except subprocess.TimeoutExpired: rc, out = "killed", ""
        L = [l for l in out.splitlines() if l.startswith("{")]; r = json.loads(L[-1]) if L else dict(status="crash", rc=rc)
        r = dict(p=p, q=q, tl=tl, h=h, **r, wall=round(time.time() - t, 1), at=time.strftime("%m-%d %H:%M")); open(O, "a").write(json.dumps(r) + "\n"); print(r, flush=True)
    if q: mps.unlink()
else: print("### 済み")
