"""12 節の計測: BT_PKG=版 python3 ut.py 出力.jsonl 並べる数 組 [札の値] [種,種]  (1 スレッド・300 秒。あるものは飛ばす)
組: a (はっきり効く 18 問 × 既定と札、種 3・4) / one:問題,問題 (札だけの試し運転) / mark (P58 × 3 並び、札とログで目印) / b (目印の出た組、既定と札、ログなし)
    / cbase (残りの問題を乱数の順に既定で解き、解けない 24 問を選ぶ) / c (その 24 問を札で)"""
import json, os, random, re, subprocess, sys, threading, time, concurrent.futures as cf
from pathlib import Path
D = Path(__file__).resolve().parent; C = D.parents[1] / ".miplib_cache"; PERM = Path("/tmp/claude-0/s/809812516118/scratchpad/perm58")
sys.path.insert(0, str(D.parent / "binpackcut_20261229")); from run_opt import opt
out, par, what = D / sys.argv[1], int(sys.argv[2]), sys.argv[3]; form = sys.argv[4] if len(sys.argv) > 4 else "1"; PKG = Path(os.environ["BT_PKG"])
seeds = [int(s) for s in sys.argv[5].split(",")] if len(sys.argv) > 5 else [3, 4]
S = json.loads((D / "sets.json").read_text()); P58 = S["p58"]; X = "x1 q1 q2".split(); rd = lambda f: [json.loads(l) for l in open(D / f)] if (D / f).exists() else []
WIN = [r["problem"] for r in rd("ser.jsonl") if r.get("win")]; INF = {l.split()[1] for l in open(D.parents[1] / "scripts/miplib2017-v31.solu") if l.startswith("=inf=")}
REST = sorted({n for k in S for n in S[k]} - set(WIN)); random.Random(20261230).shuffle(REST); ok = lambda r: r["status"] in ("optimal", "infeasible")
if what == "a": J = [(n, "q0", s, a, 1) for s in seeds for n in WIN for a in ("off", form)]
elif what.startswith("one:"): J = [(n, "q0", s, form, 1) for s in seeds for n in (WIN if what == "one:win" else what[4:].split(","))]
elif what == "mark": J = [(n, x, 1, form, 1) for n in P58 for x in X]
elif what == "b": J = [(r["problem"], r["perm"], s, a, 0) for s in (1, 2) for i, r in enumerate(r for r in rd("ut_mark.jsonl") if r["mark"]) for a in (("off", form) if (i + s) % 2 else (form, "off"))]
elif what == "cbase": J = [(n, "q0", 1, "off", 1) for n in REST]
else:
    B = {r["problem"]: r for r in rd("ut_cbase.jsonl")}; J = [(n, "q0", 1, form, 1) for n in [n for n in REST if n in B and not ok(B[n]) and "crash" not in B[n]["status"]][:24]]
key = lambda r: (r["problem"], r["perm"], r["seed"], r["arm"]); done = {key(r): r for r in rd(sys.argv[1])}; lock = threading.Lock(); T0 = time.time(); bad = threading.Event()
def job(j):
    n, x, s, a, log = j
    if (n, x, s, a) in done or bad.is_set() or time.time() - T0 > 60 * float(os.environ.get("BT_MIN", "110")): return
    if what == "cbase" and sum(not ok(r) for r in done.values()) >= 24: return
    f = PERM / f"{n}__{x}.mps" if x in ("q1", "q2") else C / f"{n}.mps"
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(PYTHONPATH=str(PKG), OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED=str(s))
    if x != "x1": env["ENOMOTO_MIP_REORDER"] = "0"
    if log: env["ENOMOTO_MIP_LOG"] = "1"
    if a != "off": env["ENOMOTO_MIP_UTRY"] = a
    p = subprocess.Popen([sys.executable, str(D / "worker.py"), str(f), os.environ.get("UT_TL", "300"), "-", "-"], cwd="/", env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace")
    keep, lbs, t0, pan = [], [], time.time(), 0   # 下界の推移 [秒, 下界 (最小化の形)] は、進みの行・木の始めの行・当たりの行が出た時刻で取る
    for l in p.stderr:
        pan += "panicked" in l
        if l.startswith("BOUNDTRY: solve start"): t0 = time.time()
        if "MIP: UTRY:" in l: keep.append(l.rstrip())
        q = re.search(r"nodes .* lb (\S+)", l) if l.startswith("MIP: ") else re.search(r"TRSTAT: tree start .* lb (\S+)", l)
        if "UTRY:" in l and "-> proved" in l: q = re.search(r" U (\S+)", l)
        try: v = float(q[1]) if q else None
        except ValueError: v = None
        if v is not None and abs(v) < 1e29 and (not lbs or v > lbs[-1][1] + 1e-9 * max(1, abs(v))): lbs.append([round(time.time() - t0, 1), v])
    so = p.stdout.read(); p.wait()
    try: r = json.loads(so.splitlines()[-1])
    except Exception: r = dict(status=f"crash rc {p.returncode}", objective=None, bound=None, nodes=None, time=None)
    m = keep; T = [re.search(r"-> (no proof|proved) at stage (.), work ([\d.]+) \(([\d.]+)s\)", l) for l in m]
    T = [[t[1] == "proved", t[2], float(t[3]), float(t[4])] for t in T if t]
    r = dict(problem=n, perm=x, seed=s, arm=a, **r, mark=len(m), hits=sum(t[0] for t in T), work=round(sum(t[2] for t in T), 1), secs=round(sum(t[3] for t in T), 1), tries=T[:60], lbs=lbs[:80], panic=pan, opt=opt(n)); o = r["opt"]
    tol = lambda v: 1.01e-4 * max(1, abs(v))
    # 誤り: 最適と言った値の違い、解のある問題の「解なし」、正しい最適値を越えた下界
    sg = -1 if r["bound"] is not None and r["objective"] is not None and r["bound"] > r["objective"] + tol(r["objective"]) else 1
    if r["status"] == "optimal" and o is not None and abs(r["objective"] - o) > tol(o) or r["status"] == "infeasible" and n not in INF or o is not None and r["bound"] is not None and sg * (r["bound"] - o) > tol(o) and r["objective"] is not None: r["WRONG"] = True; bad.set()
    if m: g = D / "log/ut"; g.mkdir(parents=True, exist_ok=True); (g / f"{n}_{x}_s{s}_{a}.txt").write_text("\n".join(l[:420] for l in m[:200]) + "\n" + so)
    with lock: done[n, x, s, a] = r; open(out, "a").write(json.dumps(r, ensure_ascii=False) + "\n"); print(time.strftime("%H:%M"), n, x, s, a, r["status"], r["time"], "下界", r["bound"], "解", r["objective"], "最適", o, "試し", len(m), "当たり", r["hits"], "秒", r["secs"], "**誤り**" if "WRONG" in r else "", "**panic**" if r["panic"] else "", flush=True)
M = D.parents[1] / ".git/measuring"; M.write_text(f"pid {os.getpid()}\nwhat ut\n")
try:
    with cf.ThreadPoolExecutor(par) as ex: list(ex.map(job, J))
finally: M.unlink(missing_ok=True)
print("残り", len([j for j in J if j[:4] not in done]), "**誤りで止めた**" if bad.is_set() else "")
