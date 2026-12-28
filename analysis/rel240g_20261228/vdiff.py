"""版の差の 30 問 (vpick.json) を、4T・元の並び・1e-4・600 秒・種 1 で、元の版 (cfg の 4) と新しい版 (cfg の 1) の ENOMOTO で交互に回す: python vdiff.py k/n [--mins=75]  → res_vdiff_k.jsonl に足す (続きから)
k/n: 30 問を n 台で分けたときの k 番 (0 から)。ENOMOTO だけ・HiGHS だけの層が片寄らないよう、層ごとに順に配る。同じ問題の 2 回は同じ台で続けて回し、どちらが先かは番号で入れ替える。
作業木は es_rel240g (setup.sh 4) と es_rel240g_t1 (setup.sh 1)。集計: python vdiff.py --sum"""
import atexit, json, math, os, signal, socket, subprocess, sys, time
from pathlib import Path
import cfg
D = Path(__file__).resolve().parent; WT = D.parents[1]; PK = json.loads((D / "vpick.json").read_text()); L = PK["E だけ"] + PK["H だけ"]; V = {"old": 4, "new": 1}
R = {(r["problem"], r["arm"]): r for f in sorted(D.glob("res_vdiff_*.jsonl")) for r in map(json.loads, open(f))}
if "--sum" in sys.argv:
    ok = lambda r: r["status"] in ("optimal", "infeasible")  # noqa: E731
    for nm, ps in [("全部", L), *PK.items()]:
        ps = [p for p in ps if (p, "old") in R and (p, "new") in R]; n = len(ps)
        if n < 2: print(nm, n, "問"); continue
        v = [math.log(((min(R[p, "new"]["time"], cfg.TL) if ok(R[p, "new"]) else cfg.TL) + 10) / ((min(R[p, "old"]["time"], cfg.TL) if ok(R[p, "old"]) else cfg.TL) + 10)) for p in ps]; m = sum(v) / n; se = (sum((x - m) ** 2 for x in v) / (n - 1) / n) ** .5
        print(f"{nm} {n} 問: 新 / 元 {math.exp(m):.3f} [{math.exp(m - 1.96 * se):.3f}, {math.exp(m + 1.96 * se):.3f}]、解けた数 元 {sum(ok(R[p, 'old']) for p in ps)} → 新 {sum(ok(R[p, 'new']) for p in ps)}")
    sys.exit()
if len(sys.argv) < 2 or "/" not in sys.argv[1]: sys.exit(__doc__)
k, n = map(int, sys.argv[1].split("/")); assert 0 <= k < n; O = D / f"res_vdiff_{k}.jsonl"; MINS = float(next((a[7:] for a in sys.argv if a.startswith("--mins=")), 75)); T0 = time.time(); sys.path.insert(0, str(WT / "scripts")); import run_miplib_benchmark as rb  # noqa: E402
sh = lambda *a: subprocess.run(a, capture_output=True, text=True)  # noqa: E731
for th in V.values():
    S = WT.parent / cfg.DIRS[th]
    if sh("git", "-C", str(S), "diff", "--quiet", cfg.BUILDS[th], "--", ":/src", ":/python", ":/Cargo.toml", ":/Cargo.lock", ":/pyproject.toml").returncode: sys.exit(f"{S} の src などが {cfg.BUILDS[th][:10]} と違う")
    os.environ["PYTHONPATH"] = str(S / "python"); pf = sh("bash", str(S / "scripts/preflight.sh"))
    if pf.returncode: sys.exit(pf.stdout + "\npreflight が NG")
MARK = Path(sh("git", "-C", str(WT), "rev-parse", "--absolute-git-dir").stdout.strip()) / "measuring"
if MARK.exists(): sys.exit("ほかの計測中 (.git/measuring がある)")
MARK.write_text(f"pid {os.getpid()}\nwhat rel240g vdiff {k}/{n}\nstart {time.strftime('%F %T')}\n"); atexit.register(lambda: MARK.unlink(missing_ok=True)); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
CPU = next(l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name"))
for i, p in enumerate(L):
    if i % n != k: continue
    if time.time() - T0 > MINS * 60: print("### 区切り (同じコマンドで続きから)"); break
    if all((p, a) in R for a in V): continue
    mps = rb.fetch(p, WT / ".miplib_cache")
    for a in (("old", "new") if i // n % 2 else ("new", "old")):
        if (p, a) in R: continue
        e = {x: y for x, y in os.environ.items() if not x.startswith("ENOMOTO_")}; e.update(PYTHONPATH=str(WT.parent / cfg.DIRS[V[a]] / "python"), ENOMOTO_T_MIP_SEED=str(cfg.SEED), OPENBLAS_NUM_THREADS="1"); pr = subprocess.Popen([sys.executable, str(D / "worker.py"), "ours", str(mps), str(cfg.TL), "4", str(cfg.GAP)], cwd="/", env=e, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try: out, err = pr.communicate(timeout=cfg.TL + 300); st = "crash"
        except subprocess.TimeoutExpired: pr.kill(); out, err = pr.communicate(); st = "killed"
        g = [l for l in out.splitlines() if l.startswith("{")]; res = json.loads(g[-1]) if g else dict(status=st, rc=pr.returncode, err=err[-400:])
        r = dict(problem=p, arm=a, ver=cfg.BUILDS[V[a]][:10], th=4, perm=0, solver="ours", gap=cfg.GAP, seed=cfg.SEED, tl=cfg.TL, **res, at=time.strftime("%m-%d %H:%M:%S"), host=socket.gethostname(), cpu=CPU)
        open(O, "a").write(json.dumps(r, ensure_ascii=False) + "\n"); R[p, a] = r; print(r["at"], p, a, r["status"], round(r.get("time") or -1, 1), r.get("objective"), r.get("bound"), flush=True)
else: print("### 済み")
