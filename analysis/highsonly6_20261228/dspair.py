# DUALSTACK=1 と既定 (ACFIX=df) の秒の比べ (1T・上限 300 秒・種 1)。問題は dscount.jsonl から: 組 A = 1 回で空きの整数列の 1% 以上を足した、組 B = 段の秒が根の 5% を超える (害の側、A を除く)。
# 使い方: python3 dspair.py 作業木 [--q=0] [--set=A|B|AB] [--mins=90] [--on=giam] [--skip=p,…] / python3 dspair.py sum [--on=giam]  (続きから回る。q1・q2 は並べ替え + REORDER=0)
import gzip, json, math, os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).parent; M = D.parent.parent; ON = next((a[5:] for a in sys.argv if a.startswith("--on=")), "1"); O = D / ("dspair.jsonl" if ON == "1" else f"dspair_{ON}.jsonl"); LD = D / ("logs_dspair" if ON == "1" else f"logs_dspair_{ON}"); TMP = Path("/tmp/claude-0/s/453630643649/scratchpad/perm58")
C = [json.loads(l) for l in open(D / "dscount.jsonl")]
A = [r["p"] for r in C if any(u[2] - u[1] >= max(1, .01 * u[0]) for u in r["used"])]
B = [r["p"] for r in C if r["p"] not in A and r["used"] and sum(u[10] for u in r["used"]) > .05 * (r["root"] or r["time"] or 1e9)]
opt = lambda k, d: next((a[len(k):] for a in sys.argv if a.startswith(k)), d)
if sys.argv[1] == "sum":
    R = {(r["p"], r["q"], r["who"]): r for r in map(json.loads, open(O))}; G = json.load(open(D.parent / "rel240g_20261228/solu.json"))
    gap = lambda r: 0.0 if r["status"] in ("optimal", "infeasible") else (abs(r["objective"] - r["bound"]) / max(abs(r["objective"]), 1e-9) if r.get("objective") is not None and r.get("bound") is not None else 9.9)
    for nm, S in (("A 足し前 1% 以上", A), ("B 段が根の 5% 超", B)):
        for q in (0, 1, 2):
            g = []; so = [0, 0]
            for p in S:
                a, b = R.get((p, q, "on")), R.get((p, q, "off"))
                if not a or not b: continue
                so[0] += b["status"] != "time_limit"; so[1] += a["status"] != "time_limit"; x = (a["time"] + 1) / (b["time"] + 1); g.append((x, p))
                print(f"  {nm[0]} q{q} {p[:26]:26} 切 {b['time']:7.2f} {b['status'][:8]:8} 差 {gap(b):.4f} 再 {b['nrst']} | 入 {a['time']:7.2f} {a['status'][:8]:8} 差 {gap(a):.4f} 再 {a['nrst']} | 比 {x:.3f}")
            if g: print(f"{nm} q{q}: {len(g)} 組、比 {math.exp(sum(math.log(x) for x, _ in g) / len(g)):.3f}、0.9 未満 {sum(x < .9 for x, _ in g)}・1.1 超 {sum(x > 1.1 for x, _ in g)}、解けた数 切 {so[0]} 入 {so[1]}")
    sys.exit()
W = Path(sys.argv[1]).resolve(); SRC = (W / "SRC").read_text().strip(); T0 = time.time(); mins = float(opt("--mins=", 90)); Q = int(opt("--q=", 0)); ST = opt("--set=", "AB"); TMP.mkdir(exist_ok=True); LD.mkdir(exist_ok=True)
done = {(r["p"], r["q"], r["who"]) for r in map(json.loads, open(O))} if O.exists() else set()
def run(p, who):
    if (p, Q, who) in done: return
    mps = src = M / f".miplib_cache/{p}.mps"
    env = {a: b for a, b in os.environ.items() if not a.startswith("ENOMOTO_")} | dict(OPENBLAS_NUM_THREADS="1", ENOMOTO_T_COEF_TIGHTEN_EXACT="2", PYTHONPATH=str(W / "python"), ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1")
    if who == "on": env["ENOMOTO_MIP_DUALSTACK"] = ON
    if Q:
        env["ENOMOTO_MIP_REORDER"] = "0"; mps = TMP / f"{p}__q{Q}.mps"
        if not mps.exists(): subprocess.run([sys.executable, "-I", str(D.parent / "frac_20261226/permute_mps.py"), str(src), str(mps), str(Q)], check=True)
    x = subprocess.run([sys.executable, str(D.parent / "rel240g_20261228/worker.py"), "ours", str(mps), "300", "1", "1e-4"], cwd="/", env=env, capture_output=True, text=True, errors="replace")
    with gzip.open(LD / f"{p}_q{Q}_{who}.log.gz", "wt") as f: f.write(x.stdout + "\n" + "\n".join(l for l in x.stderr.splitlines() if re.search(r"DUALSTACK|ACFIX|ROOTRESTART2|restart|TRSTAT|solve_mip ends|SHRINK", l)))
    L = [l[l.index("{"):] for l in x.stdout.splitlines() if l.startswith(("RES {", "{"))]; r = json.loads(L[-1]) if L else dict(status="crash", rc=x.returncode, time=300.0)
    r = dict(p=p, q=Q, who=who, **{k: r.get(k) for k in ("status", "rc", "objective", "bound", "nodes", "time")}, nrst=len(re.findall(r"^MIP: restart \d+ \(", x.stderr, re.M)), src=SRC, at=time.strftime("%m-%d %H:%M"))
    open(O, "a").write(json.dumps(r) + "\n"); print(p, Q, who, r["status"], r["nodes"], round(r["time"] or -1, 2), "再", r["nrst"], flush=True)
def pair(ip):
    i, p = ip
    if time.time() - T0 > mins * 60: return
    for w in (("on", "off") if i % 2 else ("off", "on")): run(p, w)
P = (A if "A" in ST else []) + (B if "B" in ST else []); P = [p for p in P if p not in opt("--skip=", "").split(",")]; mk = M / ".git/measuring"; mk.write_text(f"pid {os.getpid()}\nwhat dspair\n")
try:
    with ThreadPoolExecutor(3) as ex: list(ex.map(pair, enumerate(P)))
finally: mk.unlink(missing_ok=True)
print(len(A), len(B), "問 q", Q, "###", "区切り" if time.time() - T0 > mins * 60 else "済み")
