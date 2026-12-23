"""worse031 (0.3.1 より遅くなったように見える問題の確かめ、HEAD5 の依頼 2026-12-23)。リポジトリの根から:
    python3 analysis/worse031_20261223/run.py main            # 0.3.1 と先端、種 1〜3、1 本ずつ (秒の比べ)。res_main.jsonl
    python3 analysis/worse031_20261223/run.py abl --jobs 問題:スレッド:種[,...] --arms 名前[=K=V[+K=V...]] ... [--par N] [--out res_abl.jsonl] [--tl 秒]
    python3 analysis/worse031_20261223/run.py slow7           # P58 1T で 0.3.1 より遅かった 7 問 × 種 1〜5、1 本ずつ (7 節)。res_slow7.jsonl
      先端の版は slow7_tip.txt (setup_slow7.sh が作業木 ../es_tip7 に作って build する)。先端の腕には ENOMOTO_MIP_RSTPREV=nr を足す。
      腕の順は種の奇偶で入れ替える
- 版は VER の 2 つ (作業木 ../es_v031・../es_wtip。cargo build --release の .so を python/enomoto_solver/ に写したもの)。
  腕 v031・tip は印なし、ほかの腕は先端に環境変数を足す。ハーネスは両方とも v031 の作業木のもの (v031cmp と同じ)。
- 環境: ENOMOTO_ を全部外し、ENOMOTO_T_MIP_SEED・ENOMOTO_MIP_THREADS (2 以上のとき)・ENOMOTO_MIP_LOG=1・OPENBLAS_NUM_THREADS=1 だけ。
- --par は 1T だけ (道筋は手間の時計で決まるのでノード数と手間で比べる。秒は並行の揺れを含むので比べに使わない)。main は必ず 1 本ずつ。
- 止めても同じコマンドで続きから回る。ログは logs/<問題>_<T>t_s<種>_<腕>.log.gz。"""
import atexit, gzip, json, os, re, signal, subprocess, sys, tempfile, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent
ROOT = D.parents[1]
VER = {"v031": (ROOT.parent / "es_v031", "c515cc5d5a"), "tip": (ROOT.parent / "es_wtip", "cbb9c817e1")}
HARN = VER["v031"][0] / "scripts/run_miplib_benchmark.py"


def opt(k, d):
    return sys.argv[sys.argv.index(k) + 1] if k in sys.argv else d


MODE = sys.argv[1]
if MODE == "slow7": VER["tip"] = (ROOT.parent / "es_tip7", (D / "slow7_tip.txt").read_text().strip())
TL = int(opt("--tl", "600"))
if MODE == "main":
    MAIN = [("neos-574665", 1), ("neos-4805882-barwon", 4), ("neos2", 1), ("neos-941313", 1)]
    arms = {"v031": {}, "tip": {}}
    jobs = [(p, t, s, a) for p, t in MAIN for s in (1, 2, 3) for a in arms]
    PAR, OUT = 1, D / "res_main.jsonl"
elif MODE == "slow7":
    arms = {"v031": {}, "tip": {"ENOMOTO_MIP_RSTPREV": "nr"}}  # 先端で既定になる見込みの RSTPREV=nr を足す (HEAD5)
    P7 = ("30n20b8", "mas74", "timtab1", "qiu", "eil33-2", "mas76", "pk1")
    jobs = [(p, 1, s, a) for s in (1, 2, 3, 4, 5) for p in P7 for a in (("v031", "tip") if s % 2 else ("tip", "v031"))]
    PAR, OUT = 1, D / "res_slow7.jsonl"
else:
    i = sys.argv.index("--arms") + 1
    arms = {}
    while i < len(sys.argv) and not sys.argv[i].startswith("--"):
        n, _, kv = sys.argv[i].partition("=")
        arms[n] = dict(x.split("=", 1) for x in kv.split("+")) if kv else {}
        i += 1
    js = [x.split(":") for x in opt("--jobs", "").split(",")]
    jobs = [(p, int(t), int(s), a) for p, t, s in js for a in arms]
    PAR, OUT = int(opt("--par", "1")), D / opt("--out", "res_abl.jsonl")
    if PAR > 1 and any(j[1] > 1 for j in jobs):
        sys.exit("--par は 1T だけ")
for a, (w, h) in VER.items():
    g = subprocess.run(["git", "-C", str(w), "rev-parse", "HEAD"], capture_output=True, text=True).stdout
    if not g.startswith(h): sys.exit(f"{a} の作業木 {w} の版が {g[:10]} で {h} でない")
    so = list((w / "python/enomoto_solver").glob("_core*.so"))
    if not so or so[0].read_bytes() != (w / "target/release/lib_core.so").read_bytes(): sys.exit(f"{a} の .so が build と違う")
busy = subprocess.run(["pgrep", "-af", "run_miplib_benchmark.py --worker|cargo |rustc "], capture_output=True, text=True).stdout.strip()
if busy: sys.exit(f"ほかの計測かビルドが走っている:\n{busy}")
MARK = Path(subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()) / "measuring"
MARK.write_text(f"pid {os.getpid()}\nwhat worse031 {MODE}\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
atexit.register(lambda: MARK.exists() and MARK.read_text().startswith(f"pid {os.getpid()}\n") and MARK.unlink())
signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
CPU = next(l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name"))
done = {(r["problem"], r["threads"], r["seed"], r["arm"]) for r in map(json.loads, OUT.read_text().splitlines()) if r["result"].get("status") != "crash"} if OUT.exists() else set()
lock = threading.Lock()


def run(j):
    p, t, s, a = j
    if j in done: return
    w, h = VER["v031" if a == "v031" else "tip"]
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(PYTHONPATH=str(w / "python"), OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED=str(s), ENOMOTO_MIP_LOG="1", **arms[a])
    if t > 1: env["ENOMOTO_MIP_THREADS"] = str(t)
    t0 = time.time()
    with tempfile.TemporaryFile("w+", errors="replace") as ef:
        pr = subprocess.Popen([sys.executable, str(HARN), "--worker-ours", str(ROOT / ".miplib_cache" / f"{p}.mps"), "--time-limit", str(TL), "--threads", str(t)],
                              cwd="/", env=env, stdout=subprocess.PIPE, stderr=ef, text=True)
        try: out, _ = pr.communicate(timeout=TL + 300)
        except subprocess.TimeoutExpired: pr.kill(); out, _ = pr.communicate()
        ef.seek(0); log = ef.read()
    try: res = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
    except Exception: res = {"status": "crash", "returncode": pr.returncode}  # noqa: BLE001
    res.pop("trace", None)
    with gzip.open(D / "logs" / f"{p}_{t}t_s{s}_{a}.log.gz", "wt") as f: f.write(log)
    tk = re.findall(r"^.*MIP: TICKS.*$", log, re.M)
    with lock, open(OUT, "a") as f:
        f.write(json.dumps({"problem": p, "threads": t, "seed": s, "arm": a, "env": arms[a], "tl": TL, "par": PAR, "result": res, "wall": round(time.time() - t0, 1),
                            "ticks": tk[-1][:600] if tk else None, "commit": h, "cpu": CPU, "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
    print(p, t, s, a, res.get("status"), res.get("objective"), res.get("nodes"), round(res.get("time") or 0, 1), flush=True)


with ThreadPoolExecutor(PAR) as ex: list(ex.map(run, jobs))
print("all-done")
