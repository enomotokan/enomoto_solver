"""losers (v031cmp で 0.3.1 は解けて先端は解けなかった 3 問を種 2・3 で見直す、HEAD5 の依頼 2026-12-21)。
analysis/v031cmp_20261221/run.py の写しで、違いは次だけ: 分担表の代わりに LOSERS × 種 SEEDS × 腕 (v031・tip) を回す、種を行と環境に入れる、
済んだ行の鍵に種を入れる、出力は losers/res_seeds.jsonl。リポジトリの根から python3 analysis/v031cmp_20261221/losers/run_seed.py
以下はもとの run.py の説明:
リポジトリの根から:
    python3 analysis/v031cmp_20261221/run.py 分担名 [--no-preflight]
- 分担表 shards.json の 分担名 の [問題, スレッド, 腕] を順に解き、res_<分担名>.jsonl に 1 行ずつ足す。
  止めても同じコマンドで続きから回る (同じ (問題, スレッド, 腕) の行があれば飛ばす。crash・取得失敗の行は次の回にやり直す)。
- 腕 v031・tip は、それぞれの作業木 (環境変数 WT_V031・WT_TIP、既定 ../es_v031・../es_tip。setup.sh で作る) の python/ を
  PYTHONPATH の先頭に足して読む (もとの PYTHONPATH は後ろに残す)。計測のハーネス scripts/run_miplib_benchmark.py --worker-ours はこのチェックアウトのもの
  (c515cc5d5a と同じ中身。始めに確かめる)。問題の .mps はこのチェックアウトの .miplib_cache。
- 環境: ENOMOTO_ で始まる変数を全部外し、ENOMOTO_T_MIP_SEED=1 (種 1)、ENOMOTO_MIP_THREADS=スレッド数 (ハーネスの
  run_worker と同じ。1 スレッドでは付けない)、OPENBLAS_NUM_THREADS=1 だけを置く。印・ログの変数は付けない (既定のまま)。
- 600 秒 (分担表の tl)。上限 + 300 秒を過ぎたら打ち切って killed。ソルバーは同時に 1 つ。
- 始めに確かめる (外れたら止まる): 作業木の版が cfg.V031・cfg.TIP で src などに変更がないこと、.so が target/release/lib_core.so
  と同じこと、import の道がその作業木の python/ であること、ハーネスが c515cc5d5a と同じこと、ほかの計測・ビルドが
  走っていないこと、ディスクの空き (後の 3 つは --no-preflight で省く。勧めない)。
- 計測の間、計測中の印 <git dir>/measuring を置き、終わったら消す。drop_caches は呼ばない。
- 行ごとに台の識別 (host・cpu・mhz・nproc)、作業木・版、最大 RSS を残す。"""
import atexit, json, os, signal, socket, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent.parent
ROOT = D.parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(D))
import run_miplib_benchmark as rb  # noqa: E402
import cfg  # noqa: E402
NO_PREFLIGHT = "--no-preflight" in sys.argv
argv = [x for x in sys.argv if x != "--no-preflight"]
NAME = "losers"
# 問題・種は環境変数 LOS_PROBS・LOS_SEEDS (コンマ区切り) で替えられる
LOSERS = os.environ.get("LOS_PROBS", "comp08-2idx,drayage-25-27,ci-s4").split(",")
SEEDS = [int(x) for x in os.environ.get("LOS_SEEDS", "2,3").split(",")]
mine = [(p, 1, arm, 600, sd) for sd in SEEDS for p in LOSERS for arm in cfg.ARMS]
OUT = D / "losers/res_seeds.jsonl"
WT = {"v031": Path(os.environ.get("WT_V031") or ROOT.parent / "es_v031"), "tip": Path(os.environ.get("WT_TIP") or ROOT.parent / "es_tip")}
HASH = {"v031": cfg.V031, "tip": cfg.TIP}
PATHS = ["--", "src", "python", "Cargo.toml", "Cargo.lock", "pyproject.toml"]


def env_for(arm, th, seed=1):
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
    if h != HASH[arm]:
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
if subprocess.run(["git", "-C", str(ROOT), "diff", "--quiet", cfg.V031, "--", "scripts/run_miplib_benchmark.py"]).returncode != 0:
    sys.exit("このチェックアウトの scripts/run_miplib_benchmark.py が c515cc5d5a と違う")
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
if OUT.exists():
    for l in OUT.read_text().splitlines():
        if l.strip():
            r = json.loads(l)
            if r["result"].get("status") not in ("crash", "fetch_error"):
                done.add((r["problem"], r["threads"], r["arm"], r.get("seed", 1)))
GITDIR = Path(subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip())
MARK = GITDIR / "measuring"
MARK.write_text(f"pid {os.getpid()}\nwhat v031cmp 分担 {NAME} → {OUT.name}\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")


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


def run(arm, th, mps, tl, seed):
    t0 = time.time(); peak = 0.0; killed = False
    with tempfile.TemporaryFile("w+") as ef:
        pr = subprocess.Popen([sys.executable, str(ROOT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(tl), "--threads", str(th)],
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


for p, th, arm, tl, seed in mine:
    if (p, th, arm, seed) in done: continue
    for attempt in range(5):
        try: mps = rb.fetch(p, ROOT / ".miplib_cache"); break
        except Exception as e: err = e; time.sleep(30)  # noqa: BLE001
    else:
        with open(OUT, "a") as f: f.write(json.dumps({"problem": p, "threads": th, "arm": arm, "seed": seed, "tl": tl, "result": {"status": "fetch_error", "error": str(err)[:200]}, "shard": NAME}) + "\n")
        continue
    res, peak, wall = run(arm, th, mps, tl, seed)
    with open(OUT, "a") as f:
        f.write(json.dumps({"problem": p, "threads": th, "arm": arm, "seed": seed, "tl": tl, "result": res, "max_rss_mb": peak, "wall": wall, "shard": NAME,
                            "nproc": os.cpu_count(), "cpu": CPU, "mhz": _mhz(), "host": HOST, "wt": str(WT[arm]), "commit": HASH[arm], "ver": VER[arm],
                            "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
    print(p, th, arm, seed, res.get("status"), res.get("objective"), round(res.get("time") or 0, 1), f"{peak} MB", flush=True)
print("all-done")
