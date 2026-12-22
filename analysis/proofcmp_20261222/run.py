"""proofcmp の計測 (段 1): python3 analysis/proofcmp_20261222/run.py K <台の名> [腕の表の名] → res<表>_s<K>_<台>.jsonl (止めても同じコマンドで続きから)。
shards<表>.json の K 番目の (問題, 種) を、当方 (印なしの既定) 1T と HiGHS 1.16.1 (highspy) 1T で、600 秒、同じ台で続けて回す。
- 解探しの差を除くため、両方に最適解そのもの (MIPLIB の解のファイル sol/<問題>.sol.gz、sol.py で目的値と実行可能性を確かめた) を開始解として与える。
  当方は診断用の ENOMOTO_MIP_START_FILE (元の問題の列の順に 1 行 1 値。前処理の後の問題で実行可能なときだけ受け取る)、
  HiGHS は setSolution (hworker.py)。打ち切り値だけの形にしないのは、HiGHS 1.16.1 が MIP で objective_bound を無視するため。
  整数列の値は丸めて渡す。
  当方は前処理で最適解を外すことがある (kasai・tr12-30・beasleyC3・csched008・misc07・rout・rail507 で「not feasible in the presolved problem; dropped」)
  ので、当方にはあわせて打ち切り値 ENOMOTO_MIP_CUTOFF = 最適値 + 1e-6·max(1, |最適値|) を与える (刈り込みは最適解を持つのと同じになる。
  ただし暫定解が要る部品 (暫定解で起きる被約費用の固定・木の中の再スタートなど) は、当方が自分で最適解を見つけ直すまで働かない)。
- 当方: ENOMOTO_T_MIP_SEED=種、ENOMOTO_MIP_LOG=1 の標準エラー全体を logs/<問題>_s<種>_<腕>.log.gz に残す。
- HiGHS: random_seed=種、ログ全体を logs/<問題>_s<種>_<腕>.log.gz に残す。
- 腕の表 (段 2 で使う): arms<表>.json があれば {腕の名: {"solver": "ours"|"highs", "env": {...}, "hopt": "名前=値,..."}}。なければ ours・highs の 2 本。
OPENBLAS_NUM_THREADS=1。drop_caches はしない。計測中の印 <git dir>/measuring を置く (build_checked・push_checked が見る)。"""
import atexit, gzip, json, os, signal, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
K = int(sys.argv[1]); HOST = sys.argv[2]; TAB = sys.argv[3] if len(sys.argv) > 3 else ""
SH = json.load(open(D / f"shards{TAB}.json"))[K]
ARMS = json.load(open(D / f"arms{TAB}.json")) if (D / f"arms{TAB}.json").exists() else {"ours": {"solver": "ours"}, "highs": {"solver": "highs"}}
CUT = {r["problem"]: r["opt"] for r in json.load(open(D / "probs.json"))}
CUT.update({r["problem"]: r["opt"] for r in json.load(open(D / "probs_nat.json"))} if (D / "probs_nat.json").exists() else {})
LAT = {r["problem"]: r.get("lat_step") for r in json.load(open(D / "probs.json"))}
sys.path.insert(0, str(D))
import sol as solmod  # noqa: E402
SOLD = Path(os.environ.get("PROOFCMP_SOLDIR", "/tmp/proofcmp_sol")); SOLD.mkdir(exist_ok=True)
OUT = D / f"res{TAB}_s{K}_{HOST}.jsonl"
LOGS = D / "logs"; LOGS.mkdir(exist_ok=True)
done = {(r["problem"], r["seed"], r["arm"]) for r in map(json.loads, open(OUT)) if r["result"].get("status") != "crash"} if OUT.exists() else set()
SRC = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=9", "HEAD"], capture_output=True, text=True).stdout.strip()
GITDIR = Path(subprocess.run(["git", "-C", str(WT), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip())
MARK = GITDIR / "measuring"
MARK.write_text(f"pid {os.getpid()}\nwhat proofcmp{TAB} 分担 {K}\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")


def _unmark(*_):
    try:
        if MARK.exists() and MARK.read_text().startswith(f"pid {os.getpid()}\n"): MARK.unlink()
    except OSError: pass


atexit.register(_unmark); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env0["OPENBLAS_NUM_THREADS"] = "1"
for p, seed in SH:
    for arm, a in ARMS.items():
        if (p, seed, arm) in done: continue
        mps = rb.fetch(p, WT / ".miplib_cache")
        solver = a["solver"]; cut = CUT[p]
        sf = SOLD / f"{p}.txt"
        if not sf.exists() and not a.get("nat"):
            import highspy
            x = solmod.dense(p)[0]
            h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(str(mps)); lp = h.getLp()
            integ = [int(v) for v in lp.integrality_] if len(lp.integrality_) else [0] * len(x)
            sf.write_text("".join(f"{float(round(float(v)) if integ[j] else float(v))!r}\n" for j, v in enumerate(x)))
        env = dict(env0); env.update(a.get("env", {}))
        if solver == "ours":
            ocut = cut + 1e-6 * max(1.0, abs(cut))
            if a.get("lat") and LAT.get(p):
                # 腕 ours_lat (表 _lat): 目的値に刻み s がある問題 (当方のログの OBJINT l の格子) では、最適解を持つときの刈り込みの上限
                # (prune_limit_of: 最適値より厳密に小さい最大の格子の点 + 小さな幅) を打ち切り値として与える。当方は打ち切り値には格子の丸めを
                # 掛けないので、解を捨てた・失った間は HiGHS (最適解を持ち、目的値の整数性で刈る) より刈りが弱くなるのをそろえる
                stp = LAT[p]; ocut = cut - stp + min(1e-6 * max(1.0, abs(cut)), 0.5 * stp)
            if a.get("nat"):
                # 腕の "nat" (表 _nat、HEAD5 の 2026-12-22 の依頼): 打ち切り値も開始解も渡さない普通の解き方
                env.update(ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED=str(seed))
            else:
                env.update(ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED=str(seed), ENOMOTO_MIP_START_FILE=str(sf), ENOMOTO_MIP_CUTOFF=repr(ocut))
            cmd = [sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "600", "--threads", "1"]
        else:
            opt = f"random_seed={seed}" + ("," + a["hopt"] if a.get("hopt") else "")
            env.update(ENOMOTO_BENCH_HIGHS_LOG="1", ENOMOTO_BENCH_HIGHS_OPT=opt)
            cmd = [sys.executable, str(D / "hworker.py"), str(mps), "600", "1", str(sf)]
        t0 = time.time()
        try:
            pr = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=1000)
            out, errs, rc = pr.stdout, pr.stderr, pr.returncode
        except subprocess.TimeoutExpired as e:
            dec = lambda b: b.decode() if isinstance(b, bytes) else (b or "")  # noqa: E731
            out, errs, rc = dec(e.stdout), dec(e.stderr), "timeout"
        res = None
        for l in reversed(out.strip().splitlines()):
            if l.startswith("{"):
                try: res = json.loads(l); break
                except Exception: pass  # noqa: E701
        if res is None: res = {"status": "crash", "rc": rc}
        res.pop("solution", None)
        with gzip.open(LOGS / f"{p}_s{seed}_{arm}.log.gz", "wt") as f: f.write(errs if solver == "ours" else out + "\n" + errs)
        with open(OUT, "a") as f:
            f.write(json.dumps({"problem": p, "seed": seed, "arm": arm, "solver": solver, "env": a.get("env", {}), "hopt": a.get("hopt", ""), "opt": cut,
                                "tl": 600, "threads": 1, "src": SRC, "host": HOST, "result": res,
                                "wall": round(time.time() - t0, 1), "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
        print(p, seed, arm, res.get("status"), res.get("time"), res.get("nodes"), flush=True)
