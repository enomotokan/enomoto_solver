"""v031cmp の P58 1T で 1.3 倍より遅かった 6 問・速かった 7 問を、今日の既定の変更 (PRR_SMALLER・OBJPROBE_P・OBJPROBE の門外し・PRBEXT2=efg) の
入った先端 + ENOMOTO_MIP_SBCAPLB=1 で回し直す (HEAD5 の依頼 2026-12-23)。比べ先の v031 (c515cc5d5a) も同じ台で続けて回し直す。リポジトリの根から:
    python3 analysis/v031cmp_20261223/recheck/run.py
- 腕 v031: ../es_v031 (c515cc5d5a)。腕 new: ../es_new (NEW の版、ENOMOTO_MIP_SBCAPLB=1)。setup は ../v031cmp_20261223/setup.sh と同じ手順で作った
  (cargo build --release して target/release/lib_core.so を python/enomoto_solver/_core<EXT> に写す)。
- 解き方は ../run.py と同じ: ハーネスは v031 の作業木の scripts/run_miplib_benchmark.py --worker-ours、ENOMOTO_ の変数を全部外して
  ENOMOTO_T_MIP_SEED=1 と OPENBLAS_NUM_THREADS=1 だけ (new には SBCAPLB=1 を足す)、1T・600 秒、上限 + 300 秒で打ち切り。
  同じ問題の 2 腕は v031 → new の順に続けて回す (../run.py の分担表と同じ順)。shards.json は使わない。
- 結果は res_recheck.jsonl に 1 行ずつ足す。止めても同じコマンドで続きから回る (crash・fetch_error の行はやり直す)。
- 計測の間、主の作業木の .git/measuring に印を置く。
- 切り分け (残った遅い問題の原因の見当): `run.py --arms new,xRK,xCL --probs mas74,timtab1 --out res_abl.jsonl`。腕 xRK・xCL は new
  (SBCAPLB=1) から ROWKEEP・CLAUSELEN を 1 つずつ外す (ENOMOTO_MIP_ROWKEEP=0・ENOMOTO_MIP_CLAUSELEN=0、analysis/newdef_20261223 の run_abl.py と同じ)。"""
import atexit, json, os, signal, socket, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent
ROOT = D.parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402

V031 = "c515cc5d5a4a0518647b63001972eaa18dd02512"
NEW = "547e305ae52e15de0dd06b0b9a0cb9bd6fe47b10"  # 2026-12-23 の先端 (42792787c を含む)
WT = {"v031": ROOT.parent / "es_v031", "new": ROOT.parent / "es_new", "xRK": ROOT.parent / "es_new", "xCL": ROOT.parent / "es_new"}
HASH = {"v031": V031, "new": NEW, "xRK": NEW, "xCL": NEW}
EXTRA = {"v031": {}, "new": {"ENOMOTO_MIP_SBCAPLB": "1"}, "xRK": {"ENOMOTO_MIP_SBCAPLB": "1", "ENOMOTO_MIP_ROWKEEP": "0"}, "xCL": {"ENOMOTO_MIP_SBCAPLB": "1", "ENOMOTO_MIP_CLAUSELEN": "0"}}
def _opt(k, d):
    return sys.argv[sys.argv.index(k) + 1] if k in sys.argv else d
ARMS = _opt("--arms", "v031,new").split(",")
SLOW = ["30n20b8", "mas74", "timtab1", "qiu", "eil33-2", "mas76"]
FAST = ["misc07", "neos-911970", "neos5", "drayage-25-23", "neos-1456979", "graph20-20-1rand", "nw04"]
TL = 600
OUT = D / _opt("--out", "res_recheck.jsonl")
PATHS = ["--", "src", "python", "Cargo.toml", "Cargo.lock", "pyproject.toml"]


def env_for(arm):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env["PYTHONPATH"] = str(WT[arm] / "python") + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    env["OPENBLAS_NUM_THREADS"] = "1"
    env["ENOMOTO_T_MIP_SEED"] = "1"
    env.update(EXTRA[arm])
    return env


for arm, w in {a: WT[a] for a in ARMS}.items():
    h = subprocess.run(["git", "-C", str(w), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    if h != HASH[arm]:
        sys.exit(f"{arm} の作業木 {w} の版が {h[:10]} で {HASH[arm][:10]} でない")
    if subprocess.run(["git", "-C", str(w), "diff", "--quiet", "HEAD"] + PATHS).returncode != 0:
        sys.exit(f"{arm} の作業木 {w} に変更がある")
    so = sorted((w / "python/enomoto_solver").glob("_core*.so"))
    if not so or so[0].read_bytes() != (w / "target/release/lib_core.so").read_bytes():
        sys.exit(f"{arm} の .so が target/release/lib_core.so と違う")
    p = subprocess.run([sys.executable, "-c", "import enomoto_solver as e; print(e.__file__)"], capture_output=True, text=True, env=env_for(arm), cwd="/").stdout.strip()
    if not p.startswith(str(w / "python") + "/"):
        sys.exit(f"{arm} が作業木の python/ を読んでいない ({p!r})")
HARN = WT["v031"] / "scripts/run_miplib_benchmark.py"
busy = subprocess.run(["pgrep", "-af", "run_miplib_benchmark.py --worker|cargo |rustc "], capture_output=True, text=True).stdout.strip()
if busy:
    sys.exit(f"ほかの計測かビルドが走っている:\n{busy}")

done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        if l.strip():
            r = json.loads(l)
            if r["result"].get("status") not in ("crash", "fetch_error"): done.add((r["problem"], r["arm"]))
MARK = Path(subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()) / "measuring"
MARK.write_text(f"pid {os.getpid()}\nwhat v031cmp recheck → {OUT.name}\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
atexit.register(lambda: MARK.exists() and MARK.read_text().startswith(f"pid {os.getpid()}\n") and MARK.unlink())
signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
CPU = next((l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name")), "?")


def run(arm, mps):
    t0 = time.time(); killed = False
    with tempfile.TemporaryFile("w+") as ef:
        pr = subprocess.Popen([sys.executable, str(HARN), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", "1"],
                              cwd="/", env=env_for(arm), stdout=subprocess.PIPE, stderr=ef, text=True)
        while pr.poll() is None:
            time.sleep(0.5)
            if time.time() - t0 > TL + 300: pr.kill(); killed = True; break
        out, _ = pr.communicate()
        ef.seek(0)
        warn = [l.rstrip()[:400] for l in ef if "WARNING" in l or "panic" in l][:40]
    try: res = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
    except Exception: res = {"status": "killed" if killed else "crash", "returncode": pr.returncode}  # noqa: BLE001
    res.pop("trace", None)
    if warn: res["warn"] = warn
    return res, round(time.time() - t0, 1)


PROBS = _opt("--probs", ",".join(SLOW + FAST)).split(",")
for p in PROBS:
    mps = rb.fetch(p, ROOT / ".miplib_cache")
    for arm in ARMS:
        if (p, arm) in done: continue
        res, wall = run(arm, mps)
        with open(OUT, "a") as f:
            f.write(json.dumps({"problem": p, "group": "slow" if p in SLOW else "fast", "threads": 1, "arm": arm, "seed": 1, "tl": TL, "result": res, "wall": wall,
                                "commit": HASH[arm], "extra": EXTRA[arm], "cpu": CPU, "host": socket.gethostname(), "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
        print(p, arm, res.get("status"), res.get("objective"), round(res.get("time") or 0, 1), flush=True)
print("all-done")
