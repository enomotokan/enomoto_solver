"""根のカットを HiGHS と並べる (HEAD5 の 2026-12-13 の依頼、README)。
python run.py [出力 [問題,...]] → 240 問 (analysis/rel240d_20261209/problems.json の all) を当方・HiGHS 1.16.1 の 1T・種 1 で根まで解き、
根の LP の値 (カットの前) と根の終わりの下界を res.jsonl に足す (途中から再開できる。済んだ (問題, 腕) は飛ばす。ソルバーは同時に 1 つ)。
- ours: Model.solve(node_limit=1)。結果の root_lp_value (最初の根の LP) と root_bound (最後の根の切除平面ループの後の下界)。
  環境変数 SG_ARMS (既定 "ours,highs") で走らせる側を選ぶ。SG_ENV="K=V,..." で当方にだけ印を足し、SG_TAG で行とログに印を付ける。SG_DIAG=1 なら ENOMOTO_MIP_SEPSTAT・ENOMOTO_MIP_LOG を付け、ログ (stderr) を logs/ に残す (分離器ごとの伸び、2 節)。
- highs: highspy、mip_max_nodes = 1、mip_rel_gap = 0、threads 1、random_seed 1。ログの表の行から、Proc. = 0 の行で LpIters > 0・Cuts = 0 の最初の
  BestBound (根の LP。その前の有限の値は列の上下限からの下界のことがある) と最後の BestBound (根の終わり。再スタートがあれば後の根) を取る。
- 上限 TL 秒 (既定 300)。根が終わらなければ status で分かる (ours は time_limit、highs は Proc. = 0 のまま)。
- 当方は作業木 (この台本の 2 つ上) の python/ の .so を読む (子の PYTHONPATH をそこにする)。読み込んだ .so のパスと版・sha1 を行の
  `solver` に残し、作業木のものでなければ止める。始める前に、.so が作業木の HEAD の src の最後の変更より古ければ止める
  (2026-12-13 まで子は PYTHONPATH を決めず、site-packages の .pth が指す別の作業木の .so を読むことがあった)。
"""
import gzip, json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
TL = float(os.environ.get("SG_TL", "300"))

if len(sys.argv) > 1 and sys.argv[1] == "--ours":  # 子: 当方を 1 回
    sys.path.insert(0, str(WT / "scripts"))
    import run_miplib_benchmark as rbm
    from enomoto_solver import benchmark_highs as bh
    import enomoto_solver, enomoto_solver._core as core
    print("SOLVER " + json.dumps({"file": str(Path(core.__file__).resolve()), "version": enomoto_solver.__version__}), flush=True)
    m, _, _, _ = rbm._read_our_model_compat(bh, Path(sys.argv[2]))
    t = time.perf_counter()
    r = m.solve(None, False, TL, None, 1, 1, bool(os.environ.get("SG_DIAG")))
    out = {k: r.get(k) for k in ("status", "objective", "best_bound", "nodes", "root_bound", "root_lp_value", "root_lp_time")}
    out["time"] = time.perf_counter() - t
    print("RESULT " + json.dumps(out), flush=True)
    sys.exit(0)
if len(sys.argv) > 1 and sys.argv[1] == "--highs":  # 子: HiGHS を 1 回
    import highspy
    h = highspy.Highs()
    for k, v in (("threads", 1), ("time_limit", TL), ("mip_rel_gap", 0.0), ("mip_max_nodes", 1), ("random_seed", 1)):
        h.setOptionValue(k, v)
    h.readModel(sys.argv[2])
    h.run()
    i = h.getInfo()
    print("RESULT " + json.dumps({"status": h.modelStatusToString(h.getModelStatus()), "dual": i.mip_dual_bound,
                                  "objective": i.objective_function_value if i.primal_solution_status == 2 else None,
                                  "nodes": i.mip_node_count, "time": h.getRunTime()}), flush=True)
    sys.exit(0)

sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else D / "res.jsonl"
PROBS = sys.argv[2].split(",") if len(sys.argv) > 2 else json.loads((WT / "analysis/rel240d_20261209/problems.json").read_text())["all"]
DIAG = bool(os.environ.get("SG_DIAG"))
# SG_ENV="K=V,K2=V2": 当方にだけ足す印 (比べの腕)。SG_TAG: 行とログの名に付ける印
EXTRA = dict(kv.split("=", 1) for kv in os.environ.get("SG_ENV", "").split(",") if "=" in kv)
TAG = os.environ.get("SG_TAG", "")
COMMIT = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=9", "HEAD"], capture_output=True, text=True).stdout.strip()
DIRTY = bool(subprocess.run(["git", "-C", str(WT), "diff", "--stat", "HEAD", "--", "src"], capture_output=True, text=True).stdout.strip())
CPU = next(l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name"))
# 読み込むソルバーの確かめ (2026-12-13、HEAD5 の依頼): 子は PYTHONPATH を作業木の python/ にして当方を読み込み、読み込んだ .so の
# パスを返す。始める前に、作業木の .so が、作業木の HEAD で src・Cargo.toml を最後に変えたコミットより新しいことを確かめる
# (古いビルドや、site-packages の .pth が指す別の作業木の .so で測るのを防ぐ)。違えば止める
SO_DIR = (WT / "python" / "enomoto_solver").resolve()
SO = sorted(SO_DIR.glob("_core*.so"))
SRC_T = int(subprocess.run(["git", "-C", str(WT), "log", "-1", "--format=%ct", "HEAD", "--", "src", "Cargo.toml"], capture_output=True, text=True).stdout.strip() or 0)
if "ours" in os.environ.get("SG_ARMS", "ours,highs").split(","):
    if len(SO) != 1:
        sys.exit(f"run.py: 作業木の .so が 1 つでない: {SO}")
    if SO[0].stat().st_mtime < SRC_T:
        sys.exit(f"run.py: {SO[0]} が作業木の HEAD {COMMIT} の src の最後の変更より古い (ビルドし直す)")
SO_SHA = __import__("hashlib").sha1(SO[0].read_bytes()).hexdigest()[:12] if SO else None
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        if l.strip():
            r = json.loads(l); done.add((r["problem"], r["arm"]))

def child(kind, mps, p):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update({"OPENBLAS_NUM_THREADS": "1", "ENOMOTO_T_MIP_SEED": "1", "ENOMOTO_MIP_THREADS": "1"})
    env["PYTHONPATH"] = str(WT / "python") + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    if DIAG and kind == "ours":
        env.update({"ENOMOTO_MIP_SEPSTAT": "1", "ENOMOTO_MIP_LOG": "1"})
    if kind == "ours" and EXTRA:
        env.update(EXTRA)
    t0 = time.time()
    try:
        pr = subprocess.run([sys.executable, __file__, "--" + kind, str(mps)], capture_output=True, text=True, timeout=TL + 300, env=env, cwd=WT)
        log, err, rc = pr.stdout, pr.stderr, pr.returncode
    except subprocess.TimeoutExpired as e:
        f = lambda x: (x.decode(errors="replace") if isinstance(x, bytes) else x) or ""  # noqa: E731
        log, err, rc = f(e.stdout), f(e.stderr), "timeout"
    res, solver = None, None
    for l in log.splitlines():
        if l.startswith("RESULT "):
            res = json.loads(l[7:])
        if l.startswith("SOLVER "):
            solver = json.loads(l[7:])
    r = {"result": res, "returncode": rc, "wall": round(time.time() - t0, 1)}
    if kind == "ours":
        r["solver"] = dict(solver or {}, so_sha1=SO_SHA)
        if not solver or Path(solver["file"]).parent != SO_DIR:
            sys.exit(f"run.py: {p}: 読み込んだソルバー {solver} が作業木の {SO_DIR} のものでない")
    if kind == "highs":
        lp, last, rows, first = None, None, [], None
        for l in log.splitlines():
            t = l.split()
            if len(t) >= 13 and len(t[0]) == 1 and t[0].isalpha(): t = t[1:]
            if len(t) != 12 or not t[0].isdigit() or not t[-1].endswith("s"): continue
            try: proc, bb, cuts, its = int(t[0]), float(t[4]), int(t[7]), int(t[10])
            except ValueError: continue
            if proc != 0: continue
            rows.append([bb, cuts, int(t[8]), its, t[11]])
            if bb in (float("inf"), float("-inf")): continue
            if first is None: first = bb
            if lp is None and its > 0 and cuts == 0: lp = bb
            last = bb
        r.update({"root_lp_value": lp, "root_bound": last, "first_finite": first, "restarts": log.count("restarting"), "rows0": rows})
    else:
        r.update({k: (res or {}).get(k) for k in ("root_lp_value", "root_bound")})
    if DIAG:
        (D / "logs").mkdir(exist_ok=True)
        with gzip.open(D / "logs" / f"{p}_{kind}{'_' + TAG if TAG else ''}.log.gz", "wt") as f:
            f.write(log + "\n---- stderr ----\n" + err)
    return r

for p in PROBS:
    arms = [a for a in os.environ.get("SG_ARMS", "ours,highs").split(",") if (p, a) not in done]
    if not arms: continue
    try: mps = rb.fetch(p, WT / ".miplib_cache")
    except Exception as e:  # noqa: BLE001
        with open(OUT, "a") as f: f.write(json.dumps({"problem": p, "arm": "fetch_error", "error": str(e)[:200]}) + "\n")
        continue
    for a in arms:
        r = child(a, mps, p)
        r.update({"problem": p, "arm": a, "tl": TL, "diag": DIAG, "tag": TAG, "env": EXTRA, "commit": COMMIT, "src_dirty": DIRTY, "cpu": CPU})
        with open(OUT, "a") as f: f.write(json.dumps(r) + "\n")
        print(p, a, (r["result"] or {}).get("status"), r.get("root_lp_value"), r.get("root_bound"), r["wall"], flush=True)
