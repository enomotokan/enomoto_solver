"""10 節の計測: python3 q0.py 出力.jsonl 並べる数 組 [形]  (1 スレッド。あるものは飛ばす)
組: waihi (14 問の中の waihi、腕 3 つ) / zero (残り 13 問、既定と形) / mark (P58 × 3 並び、札 + ログで目印を探す) / p58 (目印の出た組だけ、既定と形、ログなし)"""
import json, os, re, subprocess, sys, threading, time, concurrent.futures as cf
from pathlib import Path
D = Path(__file__).resolve().parent; C = D.parents[1] / ".miplib_cache"; PERM = Path("/tmp/claude-0/s/809812516118/scratchpad/perm58")
sys.path.insert(0, str(D.parent / "binpackcut_20261229")); from run_opt import opt
out, par, what = D / sys.argv[1], int(sys.argv[2]), sys.argv[3]; form = sys.argv[4] if len(sys.argv) > 4 else "1"; PKG = Path(os.environ["BT_PKG"])
ZERO = "neos-5107597-kakapo glass4 neos-4338804-snowy supportcase42 map16715-04 rd-rplusc-21 fastxgemm-n2r6s0t2 neos-5195221-niemur dano3_5 roi2alpha3n4 supportcase26 swath3 bppc6-02".split()
INF = {l.split()[1] for l in open(D.parents[1] / "scripts/miplib2017-v31.solu") if l.startswith("=inf=")}   # もともと解なしの問題
P58 = json.loads((D / "sets.json").read_text())["p58"]; X = "x1 q1 q2".split()
if what == "waihi": J = [("neos-4532248-waihi", "q0", s, a, 1) for s in (1, 2, 3) for a in ("off", "1", "p")] + [("neos-4532248-waihi", "q0b", 1, "1", 1)]
elif what == "zero": J = [(n, "q0", s, a, 1) for s in (1, 2, 3) for n in ZERO for a in ("off", form)]
elif what == "zeros": J = [(n, "q0", s, "s", 1) for s in (1, 2, 3) for n in ["neos-4532248-waihi"] + ZERO]
elif what == "watch": J = [(n, "q0", s, a, 1) for s in (1, 2, 3) for n in "qiu mzzv42z timtab1 neos17 bnatt400 bnatt500 rocI-4-11".split() for a in ("off", "1", "s")]
elif what == "p58s": J = [(n, x, 1, a, 0) for i, n in enumerate(P58) for k, x in enumerate(X) for a in (("off", "s") if (i + k) % 2 else ("s", "off"))]
elif what == "mark": J = [(n, x, 1, form, 2) for n in P58 for x in X]
else:
    M = [(r["problem"], r["perm"]) for r in map(json.loads, open(D / "q0_mark.jsonl")) if r["mark"] and r["arm"] == form]
    J = [(n, x, s, a, 0) for s in (1, 2) for i, (n, x) in enumerate(M) for a in (("off", form) if (i + s) % 2 else (form, "off"))]
key = lambda r: (r["problem"], r["perm"], r["seed"], r["arm"]); done = {key(r) for r in map(json.loads, open(out))} if out.exists() else set(); lock = threading.Lock(); T0 = time.time(); bad = threading.Event()
def job(j):
    n, x, s, a, log = j
    if (n, x, s, a) in done or bad.is_set() or time.time() - T0 > 60 * float(os.environ.get("BT_MIN", "100")): return
    f = PERM / f"{n}__{x}.mps" if x in ("q1", "q2") else C / f"{n}.mps"
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(PYTHONPATH=str(PKG), OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED=str(s))
    if x != "x1": env["ENOMOTO_MIP_REORDER"] = "0"
    if log: env |= dict(ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_DIAG_LCGB="1")
    if a != "off": env["ENOMOTO_MIP_LCGBANK_Q0"] = a
    p = subprocess.run([sys.executable, str(D / "worker.py"), str(f), "300", "-", "-"], cwd="/", env=env, capture_output=True, text=True, errors="replace")
    try: r = json.loads(p.stdout.splitlines()[-1])
    except Exception: r = dict(status=f"crash rc {p.returncode}", objective=None, bound=None, nodes=None, time=None)
    e = p.stderr; L = [json.loads(l[5:]) for l in e.splitlines() if l.startswith("LCGB {")]; m = [l[:200] for l in e.splitlines() if "LCGBANK_Q0" in l]
    r = dict(problem=n, perm=x, seed=s, arm=a, **r, mark=len(m), first=m[:3], calls=len(L), lcg=round(sum(l["used"] for l in L), 2), uses=[[l["t"], l["used"], l["share"]] for l in L[:40]], opt=opt(n))
    if r["status"] == "optimal" and r["opt"] is not None and abs(r["objective"] - r["opt"]) > 1.01e-4 * max(1, abs(r["opt"])) or r["status"] == "infeasible" and n not in INF: r["WRONG"] = True; bad.set()
    if log == 1:
        g = D / "log/q0"; g.mkdir(parents=True, exist_ok=True); (g / f"{n}_{x}_s{s}_{a}.txt").write_text("\n".join(l[:300] for l in e.splitlines() if re.search("LCGB|LCGBANK|TRSTAT|SHRINK", l)) + "\n" + p.stdout)
    with lock: open(out, "a").write(json.dumps(r, ensure_ascii=False) + "\n"); print(time.strftime("%H:%M"), n, x, s, a, r["status"], r["time"], r["bound"], r["objective"], r["nodes"], "目印", len(m), "LCG", len(L), r["lcg"], "**誤り**" if "WRONG" in r else "", flush=True)
M = D.parents[1] / ".git/measuring"; M.write_text(f"pid {os.getpid()}\nwhat q0\n")
try:
    with cf.ThreadPoolExecutor(par) as ex: list(ex.map(job, J))
finally: M.unlink(missing_ok=True)
print("残り", len([j for j in J if j[:4] not in {key(r) for r in map(json.loads, open(out))}]), "**誤りで止めた**" if bad.is_set() else "")
