"""v031tip (0.3.1 と最新版を同じ台で並べた合計の効果、利用者への約束・HEAD5 2026-12-24) を回す。リポジトリの根から:
    python3 analysis/v031tip_20261224/run.py <t1|t4> [--no-preflight]
- analysis/v031cmp_20261221/run.py の写しを直したもの。違いは次の通り。
  - 分担表の代わりに、P58 (analysis/rowsymh_20261210/p58.txt) × 種 (cfg.SEEDS) × 2 腕を作る。
    スレッド数は引数で、1T と 4T を別々に回す。
    順は種 1 の 58 問、種 2 の 58 問。同じ (問題, 種, スレッド) の 2 腕は続けて直列に解く。
    どちらを先にするかは、問題の番号 + 種の偶奇で入れ替える。
  - 上限は cfg.TL (300 秒)。結果は res_t<スレッド>_s<種>.jsonl。同じ (問題, スレッド, 種, 腕) の行があれば飛ばす。
  - 計測のハーネスは、2 腕とも ../es_v031 の scripts/run_miplib_benchmark.py (c515cc5d5a のもの) を使う。
    このチェックアウトのハーネスは 0.3.1 の後に変わっているので、前の比べ (v031cmp) と同じ物を使う。
  - 作業木の確かめ・計測中の印・台の識別などは v031cmp と同じ。tip の版は cfg.TIP で始まるかを見る。"""
import atexit, json, os, signal, socket, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent
ROOT = D.parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(D))
import run_miplib_benchmark as rb  # noqa: E402
import cfg  # noqa: E402
NO_PREFLIGHT = "--no-preflight" in sys.argv
argv = [x for x in sys.argv if x != "--no-preflight"]
TH = {"t1": 1, "t4": 4}[argv[1]]
NAME = argv[1]
P58 = [l.split()[0] for l in (ROOT / "analysis/rowsymh_20261210/p58.txt").read_text().splitlines() if l.strip() and not l.startswith("#")]
assert len(P58) == 58, len(P58)
mine = []
# 環境変数 V031TIP_SEEDS (例 "2"、カンマ区切り) があれば cfg.SEEDS の代わりに使う (種 2 を別の台で引き取るため、Ei45 2026-12-24)
SEEDS = tuple(int(x) for x in os.environ["V031TIP_SEEDS"].split(",")) if os.environ.get("V031TIP_SEEDS") else cfg.SEEDS
for s in SEEDS:
    for i, p in enumerate(P58):
        for arm in (cfg.ARMS if (i + s) % 2 == 0 else cfg.ARMS[::-1]):
            mine.append((p, TH, s, arm, cfg.TL))
def out_for(s): return D / f"res_t{TH}_s{s}.jsonl"
HARNESS = (Path(os.environ.get("WT_V031") or ROOT.parent / "es_v031")) / "scripts/run_miplib_benchmark.py"
WT = {"v031": Path(os.environ.get("WT_V031") or ROOT.parent / "es_v031"), "tip": Path(os.environ.get("WT_TIP") or ROOT.parent / "es_tip")}
HASH = {"v031": cfg.V031, "tip": cfg.TIP}
PATHS = ["--", "src", "python", "Cargo.toml", "Cargo.lock", "pyproject.toml"]


def env_for(arm, th, seed=1):  # noqa: E302
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    # 作業木の python/ を先頭に足す (置き換えない。PYTHONPATH で highspy 1.16.1 を読ませている台があるため。HJZ2 の知らせ 2026-12-21)。
    # 先頭なので enomoto_solver は作業木のものを読む (始めに import の道を確かめる)
    env["PYTHONPATH"] = str(WT[arm] / "python") + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    env["OPENBLAS_NUM_THREADS"] = "1"
    env["ENOMOTO_T_MIP_SEED"] = str(seed)
    if th > 1:
        env["ENOMOTO_MIP_THREADS"] = str(th)
    return env


# 作業木の確かめ
VER = {}
for arm in cfg.ARMS:
    w = WT[arm]
    h = subprocess.run(["git", "-C", str(w), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    if not h.startswith(HASH[arm]):
        sys.exit(f"{arm} の作業木 {w} の版が {h[:10]!r} で {HASH[arm][:10]} でない (bash analysis/v031cmp_20261221/setup.sh)")
    if subprocess.run(["git", "-C", str(w), "diff", "--quiet", "HEAD"] + PATHS).returncode != 0:
        sys.exit(f"{arm} の作業木 {w} の src などに変更がある")
    so = sorted((w / "python/enomoto_solver").glob("_core*.so"))
    lib = w / "target/release/lib_core.so"
    if not so or not lib.exists() or so[0].read_bytes() != lib.read_bytes():
        sys.exit(f"{arm} の作業木 {w} の .so が target/release/lib_core.so と違うか、ない (setup.sh)")
    p = subprocess.run([sys.executable, "-c", "import enomoto_solver as e; print(e.__file__)"], capture_output=True, text=True, env=env_for(arm, 1), cwd="/").stdout.strip()
    if not p.startswith(str(w / "python") + "/"):
        sys.exit(f"{arm} が作業木 {w} の python/ を読んでいない ({p!r})")
    VER[arm] = f"{arm}-{HASH[arm][:10]} {p}"
    # ハーネスの --worker-ours は enomoto_solver.benchmark_highs を読み、それが highspy を import する
    if subprocess.run([sys.executable, "-c", "import enomoto_solver.benchmark_highs"], capture_output=True, env=env_for(arm, 1), cwd="/").returncode != 0:
        sys.exit(f"{arm} の環境で enomoto_solver.benchmark_highs (highspy) を import できない (pip install highspy==1.16.1 か、PYTHONPATH に highspy の置き場を足す)")
if subprocess.run(["git", "-C", str(HARNESS.parents[1]), "diff", "--quiet", cfg.V031, "--", "scripts/run_miplib_benchmark.py"]).returncode != 0:
    sys.exit(f"{HARNESS} が c515cc5d5a と違う")
print("版:", VER, flush=True)
# scripts/preflight.sh はこのチェックアウトの python/ を読むことを見るので使わない (2 つの版は作業木から読む)。
# その 6・4 節にあたる確かめ: ほかの計測・ビルドが走っていないか、計測中の印、ディスクの空き
if not NO_PREFLIGHT:
    busy = subprocess.run(["pgrep", "-af", "run_miplib_benchmark.py --worker|cargo |rustc "], capture_output=True, text=True).stdout.strip()
    if busy:
        sys.exit(f"ほかの計測かビルドが走っている:\n{busy}")
    _m = Path(subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()) / "measuring"
    if _m.exists():
        _pid = _m.read_text().split("\n", 1)[0].removeprefix("pid ").strip()
        if _pid.isdigit() and Path(f"/proc/{_pid}").exists():
            sys.exit(f"計測中の印 {_m} があり pid {_pid} が生きている")
    _st = os.statvfs(ROOT)
    if _st.f_bavail * _st.f_frsize < 5 * 2**30:
        sys.exit("ディスクの空きが 5 GB 未満")

done = set()
for s in cfg.SEEDS:
    if out_for(s).exists():
        for l in out_for(s).read_text().splitlines():
            if l.strip():
                r = json.loads(l)
                if r["result"].get("status") not in ("crash", "fetch_error"):
                    done.add((r["problem"], r["threads"], r["seed"], r["arm"]))
GITDIR = Path(subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip())
MARK = GITDIR / "measuring"
MARK.write_text(f"pid {os.getpid()}\nwhat v031tip {NAME} → res_t{TH}_s*.jsonl\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")


def _unmark(*_):
    try:
        if MARK.exists() and MARK.read_text().startswith(f"pid {os.getpid()}\n"): MARK.unlink()
    except OSError:
        pass


atexit.register(_unmark)
signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
HOST = socket.gethostname()


def _cpu():
    try:
        m = next(l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name"))
        g = int(next(l.split()[1] for l in open("/proc/meminfo") if l.startswith("MemTotal:"))) / 2**20
        return f"{m} / {g:.0f} GB"
    except Exception:  # noqa: BLE001
        return "?"


def _mhz():
    try:
        return float(next(l.split(":", 1)[1] for l in open("/proc/cpuinfo") if l.startswith("cpu MHz")))
    except Exception:  # noqa: BLE001
        return None


CPU = _cpu()


def rss_mb(pid):
    try:
        for l in open(f"/proc/{pid}/status"):
            if l.startswith("VmRSS:"): return int(l.split()[1]) / 1024
    except OSError:
        pass
    return 0.0


def run(arm, th, seed, mps, tl):
    t0 = time.time(); peak = 0.0; killed = False
    with tempfile.TemporaryFile("w+") as ef:
        pr = subprocess.Popen([sys.executable, str(HARNESS), "--worker-ours", str(mps), "--time-limit", str(tl), "--threads", str(th)],
                              cwd="/", env=env_for(arm, th, seed), stdout=subprocess.PIPE, stderr=ef, text=True)
        while pr.poll() is None:
            peak = max(peak, rss_mb(pr.pid)); time.sleep(0.5)
            if time.time() - t0 > tl + 300: pr.kill(); killed = True; break
        out, _ = pr.communicate()
        ef.seek(0)
        warn = [l.rstrip()[:400] for l in ef if "WARNING" in l or "panic" in l][:40]
    try: res = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
    except Exception: res = {"status": "killed" if killed else "crash", "returncode": pr.returncode}  # noqa: BLE001
    res.pop("trace", None)
    if warn: res["warn"] = warn
    return res, round(peak), round(time.time() - t0, 1)


for p, th, seed, arm, tl in mine:
    if (p, th, seed, arm) in done: continue
    OUT = out_for(seed)
    for attempt in range(5):
        try: mps = rb.fetch(p, ROOT / ".miplib_cache"); break
        except Exception as e: err = e; time.sleep(30)  # noqa: BLE001
    else:
        with open(OUT, "a") as f: f.write(json.dumps({"problem": p, "threads": th, "seed": seed, "arm": arm, "tl": tl, "result": {"status": "fetch_error", "error": str(err)[:200]}, "shard": NAME}) + "\n")
        continue
    res, peak, wall = run(arm, th, seed, mps, tl)
    with open(OUT, "a") as f:
        f.write(json.dumps({"problem": p, "threads": th, "arm": arm, "seed": seed, "tl": tl, "result": res, "max_rss_mb": peak, "wall": wall, "shard": NAME,
                            "nproc": os.cpu_count(), "cpu": CPU, "mhz": _mhz(), "host": HOST, "wt": str(WT[arm]), "commit": HASH[arm], "ver": VER[arm],
                            "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
    print(p, th, seed, arm, res.get("status"), res.get("objective"), round(res.get("time") or 0, 1), f"{peak} MB", flush=True)
print("all-done")
