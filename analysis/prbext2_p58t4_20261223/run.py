"""PRBEXT2=ef の P58 4T の計測 (HEAD5 の依頼 2026-12-23、H7if)。腕は def (既定) と ef (ENOMOTO_MIP_PRBEXT2=ef) だけで、ほかの ENOMOTO_ は付けない。
使い方 (本体の木の根から): python3 analysis/prbext2_p58t4_20261223/run.py <版の作業木> [出力 jsonl] [腕,腕 (既定 def,ef)]
- 出力の既定は HJZ2 の作業表の analysis/det1tfg_20261222/prbext/res_p58_t4_ef_H7if.jsonl。腕 p0 (ENOMOTO_MIP_PRBEXT=0) は時間があれば後から別の回で足す。
- 環境変数 RUN_PROBS (問題,問題,...)・RUN_SEEDS (種,種,...) で問題と種を選べる (既定は P58 と種 1)。腕 efg (ENOMOTO_MIP_PRBEXT2=efg、0ac84d078 以降) もある。
- 版は HJZ2 の PRBEXT2=ef の差分を 0c634b81b に当てたもの (作業木で手元のコミットにしてある。HJZ2 が後で d1e8e4149 として push する)。
- 問題は P58 (analysis/actc2_20261210/shards.json の "P58")、4 スレッド、300 秒、種 1。同じ問題の 2 腕を続けて解き、腕の順は問題ごとに入れ替える。
- 版の作業木の python と scripts/run_miplib_benchmark.py の --worker-ours で解く (ENOMOTO_ を外し、腕の設定だけ足す)。
- 同じ (問題, 腕) の行があれば飛ばす (止まったら同じコマンドで続きから)。crash の行はやり直す。
- 計測中の印 (本体と作業木の git dir の measuring) を置く。"""
import atexit, json, os, signal, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]
WT = Path(sys.argv[1]).resolve()
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else MAIN / "analysis/det1tfg_20261222/prbext/res_p58_t4_ef_H7if.jsonl"
if not OUT.is_absolute(): OUT = MAIN / OUT
ALL_ARMS = {"def": {}, "ef": {"ENOMOTO_MIP_PRBEXT2": "ef"}, "p0": {"ENOMOTO_MIP_PRBEXT": "0"}, "efg": {"ENOMOTO_MIP_PRBEXT2": "efg"}}
ARMS = {a: ALL_ARMS[a] for a in (sys.argv[3].split(",") if len(sys.argv) > 3 else ["def", "ef"])}
TH, TL = "4", 300
SEEDS = [int(x) for x in os.environ.get("RUN_SEEDS", "1").split(",")]
PROBS = os.environ["RUN_PROBS"].split(",") if os.environ.get("RUN_PROBS") else json.load(open(MAIN / "analysis/actc2_20261210/shards.json"))["P58"]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
commit = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=10", "HEAD"], capture_output=True, text=True).stdout.strip()
dirty = subprocess.run(["git", "-C", str(WT), "status", "--porcelain", "--untracked-files=no", "--", "src", "python", "Cargo.toml", "Cargo.lock"], capture_output=True, text=True).stdout.strip()
assert not dirty, f"版の作業木に未コミットの変更: {dirty}"
MARKS = {Path(subprocess.run(["git", "-C", str(x), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()) / "measuring" for x in (MAIN, WT)}
for m in MARKS:
    m.write_text(f"pid {os.getpid()}\nwhat prbext2 p58 4T (H7if)\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")


def _unmark(*_):
    for m in MARKS:
        try:
            if m.exists() and m.read_text().startswith(f"pid {os.getpid()}\n"): m.unlink()
        except OSError: pass
atexit.register(_unmark); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
CPU = next((l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name")), "?")
done = {(r["problem"], r["seed"], r["arm"]) for r in map(json.loads, open(OUT)) if r["result"].get("status") != "crash"} if OUT.exists() else set()
print("版", commit, "作業木", WT, "残り", sum((p, sd, a) not in done for p in PROBS for sd in SEEDS for a in ARMS), flush=True)
for i, (p, SEED) in enumerate([(p, sd) for p in PROBS for sd in SEEDS]):
    order = list(ARMS) if i % 2 == 0 else list(ARMS)[::-1]
    for arm in order:
        if (p, SEED, arm) in done: continue
        mps = rb.fetch(p, MAIN / ".miplib_cache")
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(PYTHONPATH=str(WT / "python"), OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_THREADS=TH, ENOMOTO_T_MIP_SEED=str(SEED), **ARMS[arm])
        t0 = time.time()
        try:
            pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", TH],
                                cwd="/", env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, timeout=TL + 300)
            js = [l for l in pr.stdout.splitlines() if l.startswith("{")]
            res = json.loads(js[-1]) if js else {"status": "crash", "rc": pr.returncode}
        except subprocess.TimeoutExpired:
            res = {"status": "killed"}
        res.pop("x", None); res.pop("trace", None)
        row = {"problem": p, "seed": SEED, "tl": TL, "th": int(TH), "arm": arm, "commit": commit, "cpu": CPU, "result": res,
               "wall": round(time.time() - t0, 1), "at": time.strftime("%m-%d %H:%M:%S")}
        with open(OUT, "a") as fo: fo.write(json.dumps(row) + "\n")
        print(p, SEED, arm, res.get("status"), res.get("time"), res.get("nodes"), flush=True)
print("all-done")
