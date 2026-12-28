"""rel240g の分担を回す: python run.py K [--mins=80] [--phases=0,1] [--par1=1] [--try=問題,問題 --tl=60 --build=ハッシュ]  → res_sK.jsonl (続きから)
- 段 (cfg.PHASES) の順に、分担の問題を全部回してから次の段へ。1 つの (問題, 段) の中は ENOMOTO と HiGHS を続けて回し、どちらが先かは問題の番号と段で入れ替える。
- どちらも相対ギャップ 1e-4 (gap 欄)。最適で終わって差が残った回だけ、すぐ後に 0 で回し直す (行がもう 1 つ、gap 0)。差が残らなければ 0 の時刻も同じとみる。
- 途中の報告は終わった分担だけで (summ.py の型に res_sK.jsonl を渡す)。
- --fix=1: 測り直し。res_sK.jsonl の 4T の ENOMOTO の行のうち、memory_limit で止まった回と最大メモリが 3 GB を超えた回だけを、直しを載せた版 (cfg の mem) で回し、res_fix_sK.jsonl に書く (元の行はそのまま)。
- --mins: この分を過ぎたら新しい (問題, 段) を始めない (1 組は長くて 45 分。背景の実行の上限 2 時間に収めるため)。--par1: 1T の段を何本並べるか (既定 1)。
- ソルバーは版を固定した別の作業木 (4T は隣の es_rel240g、1T は es_rel240g_t1。環境変数 REL_SRC で替えられる。setup.sh が作る) のものを読む (本体の作業木は push のたびの merge で src が進むため)。
- --moved=1: cfg.MOVED でほかの台から移された問題だけを回し、res_sKm.jsonl に書く (元の台はその問題を飛ばす)。--fix=1 も付けると、res_sKm.jsonl の行を測り直して res_fix_sKm.jsonl に書く。
- 計測中の印 .git/measuring を置く。drop_caches は呼ばない。上限 + 300 秒で止めた回は killed。crash の行は次に回したときに 1 回だけやり直す。"""
import atexit, json, os, signal, socket, subprocess, sys, tempfile, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import cfg
D = Path(__file__).resolve().parent; WT = D.parents[1]; sys.path.insert(0, str(WT / "scripts")); import run_miplib_benchmark as rb
if not any(x.isdigit() for x in sys.argv[1:]) or "--help" in sys.argv: sys.exit(__doc__ or "分担の番号が要る")  # 番号なしで計測を始めない
opt = dict(x[2:].split("=", 1) for x in sys.argv[1:] if x.startswith("--") and "=" in x); T0 = time.time()
K = next((x for x in sys.argv[1:] if x.isdigit()), "0"); TRY = opt.get("try"); TL = int(opt.get("tl", cfg.TL)); MINS = float(opt.get("mins", 80)); PAR1 = int(opt.get("par1", 1))
PH = [int(x) for x in opt.get("phases", "0,1").split(",")]; THS = {cfg.PHASES[i][0] for i in PH}; ALL = json.loads((D / "problems.json").read_text())["all"]
if len(THS) != 1: sys.exit("4T と 1T は版が違うので、段は 0,1 か 2,3 のどちらかで呼ぶ")
TH = THS.pop(); FIX = "fix" in opt
if FIX and TH != 4: sys.exit("--fix は 4T だけ")
VK = "mem" if FIX else TH; BUILD = opt.get("build", cfg.BUILDS[VK]); SRC = Path(os.environ.get("REL_SRC", WT.parent / cfg.DIRS[VK]))
MINE = TRY.split(",") if TRY else json.loads((D / "shards.json").read_text())[int(K)]; O = D / ("res_try.jsonl" if TRY else f"res_fix_s{K}.jsonl" if FIX else f"res_s{K}.jsonl")
MINE0 = MINE; MOVED = "moved" in opt  # --moved=1: ほかの台から移された問題だけを回す (cfg.MOVED)
if MOVED:
    if TRY: sys.exit("--moved は --try と一緒には使えない")
    O = D / (f"res_fix_s{K}m.jsonl" if FIX else f"res_s{K}m.jsonl")
os.environ["PYTHONPATH"] = str(SRC / "python"); sh = lambda *a: subprocess.run(a, capture_output=True, text=True)  # noqa: E731
if sh("git", "-C", str(SRC), "diff", "--quiet", BUILD, "--", ":/src", ":/python", ":/Cargo.toml", ":/Cargo.lock", ":/pyproject.toml").returncode: sys.exit(f"src などが {BUILD[:10]} と違う")
pf = sh("bash", str(SRC / "scripts/preflight.sh")); print(pf.stdout, flush=True)
if pf.returncode: sys.exit("preflight が NG")
G = Path(sh("git", "-C", str(WT), "rev-parse", "--absolute-git-dir").stdout.strip()); MARK = G / "measuring"
if MARK.exists(): sys.exit("ほかの計測中 (.git/measuring がある)")
MARK.write_text(f"pid {os.getpid()}\nwhat rel240g 分担 {K}\nstart {time.strftime('%F %T')}\n"); atexit.register(lambda: MARK.unlink(missing_ok=True)); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
INFO = dict(host=socket.gethostname(), cpu=next(l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name")), ver=cfg.BUILDS[4][:10] + "+1ee70be6fa" if FIX else BUILD[:10], shard=int(K))
rows = [json.loads(l) for l in open(O)] if O.exists() else []; key = lambda r: (r["problem"], r["th"], r["perm"], r["solver"], r["gap"], r["tl"])  # noqa: E731
done, crash, LOCK = {}, {}, threading.Lock()
for r in rows:
    if r["status"] == "crash" and not crash.get(key(r)): crash[key(r)] = 1
    else: done[key(r)] = r
SOLU = json.loads((D / "solu.json").read_text())
def doubt(r):
    """既知の答えと合わないか (全部最小化。くわしい照合は check.py)"""
    s, o, b = SOLU.get(r["problem"]), r.get("objective"), r.get("bound")
    if not s: return ""
    if s["kind"] == "inf": return f"解なしの問題に解 {o}" if o is not None else ""
    if s["kind"] != "opt": return ""
    v = s["value"]; e = 1e-6 * max(1.0, abs(v))
    if r["status"] == "infeasible": return f"最適値 {v} の問題を解なしと答えた"
    if b is not None and b > v + e: return f"下界 {b} が最適値 {v} を越えた"
    return f"解 {o} が最適値 {v} より良い" if o is not None and o < v - e else ""
def left(r):
    """最適で終わったが差が残っているか (絶対 1e-6・相対 1e-9 までは 0 とみる)"""
    return r["status"] == "optimal" and None not in (r.get("objective"), r.get("bound")) and abs(r["objective"] - r["bound"]) > max(1e-6, 1e-9 * abs(r["objective"]))
def one(p, th, q, who, gap, mps):
    k = (p, th, q, who, gap, TL)
    if k in done: return done[k]
    env = {a: b for a, b in os.environ.items() if not a.startswith("ENOMOTO_")}; env.update(ENOMOTO_T_MIP_SEED=str(cfg.SEED), OPENBLAS_NUM_THREADS="1"); t = time.time(); peak = 0
    with tempfile.TemporaryFile("w+", errors="replace") as ef:
        pr = subprocess.Popen([sys.executable, str(D / "worker.py"), who, str(mps), str(TL), str(th), str(gap)], cwd="/", env=env, stdout=subprocess.PIPE, stderr=ef, text=True); killed = False
        while pr.poll() is None:
            time.sleep(0.2)
            try: peak = max(peak, next((int(l.split()[1]) // 1024 for l in open(f"/proc/{pr.pid}/status") if l.startswith("VmHWM")), 0))
            except OSError: pass
            if time.time() - t > TL + 300: pr.kill(); killed = True
        out = pr.communicate()[0]; ef.seek(0); err = ef.read()
    try: res = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
    except (IndexError, ValueError): res = dict(status="killed" if killed else "crash", rc=pr.returncode, err=err[-400:])
    w = [l[:300] for l in err.splitlines() if "WARNING" in l][:10]
    r = dict(problem=p, th=th, perm=q, solver=who, gap=gap, seed=cfg.SEED, tl=TL, **res, wall=round(time.time() - t, 1), rss_mb=peak, at=time.strftime("%m-%d %H:%M:%S"), **INFO, **({"warn": w} if w else {}))
    with LOCK: open(O, "a").write(json.dumps(r, ensure_ascii=False) + "\n"); done[k] = r; print(r["at"], p, f"{th}T perm{q}", who, gap, r["status"], round(r.get("time") or -1, 1), r.get("objective"), r.get("bound"), flush=True)
    if doubt(r): print("!!! 食い違い", p, f"{th}T perm{q}", who, doubt(r), flush=True)
    return r
def mps_of(p, th, q):
    for i in range(5):
        try: src = Path(rb.fetch(p, WT / ".miplib_cache")); break
        except Exception as e:  # noqa: BLE001
            print("取れない", p, e, flush=True); time.sleep(20)
    else: return None
    if not q: return src
    T = WT / ".miplib_cache/perm"; T.mkdir(exist_ok=True); mps = T / f"{p}__q{q}_{th}.mps"
    subprocess.run([sys.executable, "-I", str(D.parent / "frac_20261226/permute_mps.py"), str(src), str(mps), str(q)], check=True); return mps
def unit(a):
    p, ip = a; th, q = cfg.PHASES[ip]
    ks = [(p, th, q, w, cfg.GAP, TL) for w in ("ours", "highs")]
    if all(k in done and (not left(done[k]) or k[:4] + (0.0, TL) in done) for k in ks) or time.time() - T0 > MINS * 60: return
    mps = mps_of(p, th, q)
    if mps is None: return
    who = ["ours", "highs"]
    if ((ALL.index(p) if p in ALL else 0) + ip) % 2: who.reverse()
    R = [one(p, th, q, w, cfg.GAP, mps) for w in who]
    for w, r in zip(who, R):
        if left(r): one(p, th, q, w, 0.0, mps)
    if q: mps.unlink(missing_ok=True)
if FIX:
    U = {}
    for r in map(json.loads, open(D / f"res_s{K}{'m' if MOVED else ''}.jsonl")):
        if r["solver"] == "ours" and r["th"] == 4 and (r["status"] == "memory_limit" or r["rss_mb"] > 3000) and [4, r["perm"]] in [list(cfg.PHASES[i]) for i in PH]: U.setdefault((r["problem"], r["perm"]), set()).add(r["gap"])
    print("測り直す回:", sum(map(len, U.values())), flush=True)
    for (p, q), gs in U.items():
        gs = [g for g in sorted(gs, reverse=True) if (p, 4, q, "ours", g, TL) not in done]
        if not gs or time.time() - T0 > MINS * 60: continue
        mps = mps_of(p, 4, q)
        if mps is None: continue
        R = {g: one(p, 4, q, "ours", g, mps) for g in gs}
        if cfg.GAP in R and 0.0 not in gs and left(R[cfg.GAP]): one(p, 4, q, "ours", 0.0, mps)
        if q: mps.unlink(missing_ok=True)
    PH = []
for ip in PH:
    mv = cfg.MOVED.get((int(K), ip), []); MINE = mv if MOVED else [p for p in MINE0 if TRY or p not in mv]
    with ThreadPoolExecutor(PAR1 if cfg.PHASES[ip][0] == 1 else 1) as ex: list(ex.map(unit, [(p, ip) for p in MINE]))
print("### 済み" if time.time() - T0 < MINS * 60 else "### 区切り (同じコマンドで続きから)", flush=True)
