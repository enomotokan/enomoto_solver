"""(dwchk: core2wide_20261228/run.py の写し。列生成の価格付けの答えを HiGHS と全件で突き合わせる。HEAD5 の依頼 2026-12-28 の 1)
走るたびに ENOMOTO_MIP_DWBOUND_DUMP を空の置き場 (DUMPROOT/<札>_<問題>) に置き、終わったら標準エラーの DWPRICE の行ごとに、書き出した価格付けの問題を
HiGHS (ギャップ 0、1 問 60 秒まで) で解いて、当方の示した下界が HiGHS の最適値を越えていないかを見る (判定は analysis/dwleak_20261228/chk.py と同じ)。
結果は res の "dw" に {n, bad, unk, bad_ids}。越えた問題の書き出しは bad/ に残し、置き場は消す。
(commgap: diveint_20261226/run.py の写し。job の環境変数 THREADS で 4T に、ENOMOTO_MIP_REL_GAP で許しを渡す)
diveint C (SUBA_STOP=en・DIVEINT と既定の交互比較、HEAD5 12-26 17:39 の依頼)。analysis/hloss_20261226/run.py の写し。
run_pre.py の写しに、最大 RSS (VmHWM を 0.5 秒おきに読む、analysis/vsold_20261225/run.py と同じ) を max_rss_mb として足したもの (GU3W、2026-12-25)。
束 b3・b4・b9 の走 (analysis/dynparam_20261223/run_dc.py の写し)。python3 run_pre.py jobs.json res.jsonl [作業木]
jobs.json は [[問題, ソルバー (ours|highs), 種, 秒, 札, {追加の環境変数}], ...]。続きから回る (札・問題・種・ソルバーで重複を見る)。
- 当方: 作業木 (既定 ../../../es_rb) の python/ を PYTHONPATH で読み、ENOMOTO_MIP_LOG=1・ENOMOTO_T_MIP_SEED=種。stderr 全体を
  logs/<札>_<問題>_s<種>_ours.log.gz に残す。
- HiGHS: highspy 1.16.1、ENOMOTO_BENCH_HIGHS_LOG=1、random_seed=種 (ENOMOTO_BENCH_HIGHS_OPT に足す)。ログ全体を残す。
- 1T、OPENBLAS_NUM_THREADS=1。drop_caches はしない。計測中の印 <git dir>/measuring を置く。"""
import threading, atexit, gzip, json, os, shutil, signal, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]
JOBS = json.load(open(sys.argv[1])); OUT = Path(sys.argv[2])
WT = Path(sys.argv[3]) if len(sys.argv) > 3 else MAIN
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
LOGS = D / "logs"; LOGS.mkdir(exist_ok=True)
DUMPROOT = Path(os.environ.get("DWCHK_DUMPROOT", "/tmp/claude-0/s/756211973318/scratchpad/dwdump")); BAD = D / "bad"; BAD.mkdir(exist_ok=True)

def chk(errs, dd, key):
    """DWPRICE の行ごとに HiGHS と突き合わせる (analysis/dwleak_20261228/chk.py と同じ判定)"""
    import highspy
    L = [l.rstrip("\n").split("\t") for l in errs.splitlines() if l.startswith("DWPRICE")]
    f = lambda s: float(s[5:-1]) if s.startswith("Some") else (None if s == "None" else float(s))
    bad, unk, ids = 0, 0, []
    # 番号の重なり (古い版で DWBOUND が作り直されたとき) は、ファイルが最後の行のもので上書きされている。最後の行だけ照合し、前の行は unk
    last = {l[1]: i for i, l in enumerate(L)}
    for i, l in enumerate(L):
        if last[l[1]] != i: unk += 1; continue
        h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("mip_rel_gap", 0.0); h.setOptionValue("time_limit", 60.0); h.setOptionValue("threads", 1)
        if h.readModel(str(dd / f"p{l[1]}.mps")) != highspy.HighsStatus.kOk: unk += 1; continue
        h.run()
        if h.getModelStatus() != highspy.HighsModelStatus.kOptimal: unk += 1; continue
        v = h.getInfo().objective_function_value
        z, b = f(l[5]), f(l[6]); g = float(l[7])
        lb = (min(b, (z - g * max(1, abs(z))) if (l[4] == "Optimal" and g > 0) else z) if z is not None else b)
        if lb is not None and lb > v + 1e-6 * max(1, abs(v)):
            bad += 1; ids.append(int(l[1]))
            if len(ids) <= 20: shutil.copy(dd / f"p{l[1]}.mps", BAD / f"{key}_p{l[1]}.mps")
    return {"n": len(L), "bad": bad, "unk": unk, "bad_ids": ids[:50]}

done = {(r["tag"], r["problem"], r["seed"], r["solver"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
SRC = (WT / "commit").read_text().strip()[:10] if (WT / "commit").exists() else ""
GITDIR = Path(subprocess.run(["git", "-C", str(MAIN), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip())
MARK = GITDIR / "measuring"
MARK.write_text(f"pid {os.getpid()}\nwhat dwchk {OUT.name}\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
def _unmark(*_):
    try:
        if MARK.exists() and MARK.read_text().startswith(f"pid {os.getpid()}\n"): MARK.unlink()
    except OSError: pass
atexit.register(_unmark); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env0["OPENBLAS_NUM_THREADS"] = "1"; env0["PYTHONPATH"] = str(WT / "python")
for p, solver, seed, tl, tag, extra in JOBS:
    if (tag, Path(p).stem if p.endswith(".mps") else p, seed, solver) in done: continue
    mps = Path(p) if p.endswith(".mps") else rb.fetch(p, MAIN / ".miplib_cache")
    if p.endswith(".mps"): p = Path(p).stem
    env = dict(env0)
    if solver == "ours":
        env["ENOMOTO_MIP_LOG"] = "1"; env["ENOMOTO_T_MIP_SEED"] = str(seed)
    else:
        env["ENOMOTO_BENCH_HIGHS_LOG"] = "1"
        env["ENOMOTO_BENCH_HIGHS_OPT"] = ",".join(filter(None, [f"random_seed={seed}", extra.pop("HIGHS_OPT", "")]))
    # 追加の環境変数の THREADS (2026-12-23、GZRx が足した): スレッド数 (既定 1)。ENOMOTO_MIP_THREADS にも入れる。ログの名前に _t<数> を付ける
    extra = dict(extra); th = str(extra.pop("THREADS", 1)); env["ENOMOTO_MIP_THREADS"] = th
    env.update(extra)
    key = f"{tag}_{p}_s{seed}"; dd = DUMPROOT / key; shutil.rmtree(dd, ignore_errors=True); dd.mkdir(parents=True)
    if solver == "ours": env["ENOMOTO_MIP_DWBOUND_DUMP"] = str(dd)
    t0 = time.time(); hwm = [0]
    try:
        pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), f"--worker-{solver}", str(mps), "--time-limit", str(tl), "--threads", th],
                              env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd="/")
        def _watch(pid=pr.pid, h=hwm):
            while True:
                try: h[0] = max(h[0], next(int(l.split()[1]) for l in open(f"/proc/{pid}/status") if l.startswith("VmHWM")))
                except (OSError, StopIteration): return
                time.sleep(0.5)
        threading.Thread(target=_watch, daemon=True).start()
        out, errs = pr.communicate(timeout=tl * 1.5 + 120); rc = pr.returncode
    except subprocess.TimeoutExpired:
        pr.kill(); out, errs = pr.communicate(); rc = "timeout"
    res = None
    for l in reversed(out.strip().splitlines()):
        if l.startswith("{"):
            try: res = json.loads(l); break
            except Exception: pass
    if res is None: res = {"status": "crash", "rc": rc}
    dc = next((json.loads(l[9:]) for l in errs.splitlines() if l.startswith("DYNCOUNT {")), None)
    with gzip.open(LOGS / f"{tag}_{p}_s{seed}{'' if th == '1' else '_t' + th}_{solver}.log.gz", "wt") as f: f.write(out + "\n" + errs)
    dw = chk(errs, dd, key) if solver == "ours" else None
    shutil.rmtree(dd, ignore_errors=True)
    with open(OUT, "a") as f:
        f.write(json.dumps({"tag": tag, "problem": p, "solver": solver, "seed": seed, "tl": tl, "env": extra, "threads": int(th), "src": SRC, "max_rss_mb": round(hwm[0] / 1024), "result": res, "dyncount": dc, "dw": dw, "wall": round(time.time() - t0, 1), "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
    print(tag, p, seed, solver, res.get("status"), res.get("time"), res.get("bound"), dw, flush=True)
