"""treeinc 手順 5: 既存の印を 1 つずつ変えて、最適値に届く時刻が縮むかを見る (当方だけ)。
python3 analysis/treeinc_20261222/arm.py K <台の名> [腕,腕,...] → res_arm_s<K>_<台>.jsonl (止めても同じコマンドで続きから)
- arm_shards.json の K 番目の (問題, 種) で、腕を続けて回す (同じ (問題, 種) の腕は同じ台)。1T・600 秒、ENOMOTO_T_MIP_SEED=種。
- 全腕に ENOMOTO_MIP_LOG=1・ENOMOTO_MIP_TRACE_INC=1・ENOMOTO_MIP_CUTSTOP_LOG=1 (診断、道筋は変えない) を付け、logs/arm/<問題>_s<種>_<腕>.log.gz に残す。
腕 (既定は def,p1k,p10k,rens,cut):
  def  既定
  p1k  ENOMOTO_T_MIP_HGS_PLUNGE_NODES=1000 (潜りを兄弟込み 1000 ノードまで)
  p10k ENOMOTO_T_MIP_HGS_PLUNGE_NODES=10000 (ほぼ葉か刈り込みまで潜る、HiGHS 型に近い)
  rens ENOMOTO_MIP_TREERENS=1 (暫定解のない間、木の中でも RENS)
  cut  ENOMOTO_T_MIP_CUT_ROUNDS=500・ENOMOTO_T_MIP_CUT_PHASE2_ROUNDS=500 (根のカットのラウンドの上限を上げる)
OPENBLAS_NUM_THREADS=1。計測中の印 <git dir>/measuring を置く。"""
import atexit, gzip, json, os, signal, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
ARMS = {"def": {}, "c0": {}, "h0": {}, "p1k": {"ENOMOTO_T_MIP_HGS_PLUNGE_NODES": "1000"}, "p10k": {"ENOMOTO_T_MIP_HGS_PLUNGE_NODES": "10000"},
        "rens": {"ENOMOTO_MIP_TREERENS": "1"}, "cut": {"ENOMOTO_T_MIP_CUT_ROUNDS": "500", "ENOMOTO_T_MIP_CUT_PHASE2_ROUNDS": "500"}}
K = int(sys.argv[1]); HOST = sys.argv[2]
NAMES = sys.argv[3].split(",") if len(sys.argv) > 3 else ["def", "p1k", "p10k", "rens", "cut"]
# 腕を足すとき: `名=変数=値+変数=値` の形も受ける (例: l=ENOMOTO_MIP_XXX=l)
for i, a in enumerate(NAMES):
    if "=" in a:
        n, rest = a.split("=", 1)
        ARMS[n] = dict(kv.split("=", 1) for kv in rest.split("+")); NAMES[i] = n
SH = json.load(open(D / "arm_shards.json"))["shards"][K]
OUT = D / f"res_arm_s{K}_{HOST}.jsonl"
LOGS = D / "logs" / "arm"; LOGS.mkdir(parents=True, exist_ok=True)
done = {(r["problem"], r["seed"], r["arm"]) for r in map(json.loads, open(OUT)) if r["result"].get("status") != "crash"} if OUT.exists() else set()
SRC = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=9", "HEAD"], capture_output=True, text=True).stdout.strip()
GITDIR = Path(subprocess.run(["git", "-C", str(WT), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip())
MARK = GITDIR / "measuring"
MARK.write_text(f"pid {os.getpid()}\nwhat treeinc arm 分担 {K}\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")


def _unmark(*_):
    try:
        if MARK.exists() and MARK.read_text().startswith(f"pid {os.getpid()}\n"): MARK.unlink()
    except OSError: pass


atexit.register(_unmark); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env0.update(OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_TRACE_INC="1", ENOMOTO_MIP_CUTSTOP_LOG="1")
for i, (p, seed) in enumerate(SH):
    mps = rb.fetch(p, WT / ".miplib_cache")
    names = NAMES[i % len(NAMES):] + NAMES[:i % len(NAMES)]  # 腕の順を回す
    for a in names:
        if (p, seed, a) in done: continue
        env = dict(env0, ENOMOTO_T_MIP_SEED=str(seed), **ARMS[a])
        t0 = time.time()
        try:
            pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "600", "--threads", "1"],
                                env=env, capture_output=True, text=True, timeout=1000)
            out, errs, rc = pr.stdout, pr.stderr, pr.returncode
        except subprocess.TimeoutExpired as e:
            dec = lambda b: b.decode() if isinstance(b, bytes) else (b or "")
            out, errs, rc = dec(e.stdout), dec(e.stderr), "timeout"
        res = None
        for l in reversed(out.strip().splitlines()):
            if l.startswith("{"):
                try: res = json.loads(l); break
                except Exception: pass
        if res is None: res = {"status": "crash", "rc": rc}
        res.pop("solution", None)
        with gzip.open(LOGS / f"{p}_s{seed}_{a}.log.gz", "wt") as f: f.write(errs)
        with open(OUT, "a") as f:
            f.write(json.dumps({"problem": p, "seed": seed, "arm": a, "env": ARMS[a], "src": SRC, "host": HOST, "result": res,
                                "wall": round(time.time() - t0, 1), "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
        print(p, seed, a, res.get("status"), res.get("time"), flush=True)
