"""問題を選べる計測: python run2.py 問題:設定:スレッド:種 ...。設定は def (既定)・xodef (既定に根の LP の競争の記録)・xoxi (それに XO_INTFIRST)・l (`ENOMOTO_MIP_OBJINT=hfcl`、Hermite 標準形の目的の格子)・
wp (`ENOMOTO_MIP_WAITPRUNE=1`)。`ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_TRACE_INC=1` で標準エラーを logs2/名前.log に残し、結果を res2.jsonl に足す
(同じ名前の行があれば飛ばす)。1 回 600 秒、同時に 1 つ。"""
import json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
TL = int(os.environ.get("TRIP_TL", "600"))  # 根の LP だけを見る短い回は TRIP_TL で秒を変える
CFG = {"xodef": {"ENOMOTO_MIP_XOLAZY_LOG": "1"}, "xoxi": {"ENOMOTO_MIP_XOLAZY_LOG": "1", "ENOMOTO_XO_INTFIRST": "1"}, "def": {}, "l": {"ENOMOTO_MIP_OBJINT": "hfcl"}, "wp": {"ENOMOTO_MIP_WAITPRUNE": "1"}, "lwp": {"ENOMOTO_MIP_OBJINT": "hfcl", "ENOMOTO_MIP_WAITPRUNE": "1"}}
OUT = D / "res2.jsonl"
(D / "logs2").mkdir(exist_ok=True)
done = {json.loads(l)["name"] for l in OUT.read_text().splitlines() if l.strip()} if OUT.exists() else set()
for name in sys.argv[1:]:
    if name in done:
        continue
    p, cfg, th, seed = name.split(":")
    mps = rb.fetch(p, WT / ".miplib_cache")
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENOMOTO_MIP_THREADS=th, ENOMOTO_T_MIP_SEED=seed, ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_TRACE_INC="1", **CFG[cfg])
    t0 = time.time()
    lf = D / "logs2" / f"{name.replace(':', '_')}.log"
    with open(lf, "w") as log:
        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", th],
                            cwd=WT, env=env, stdout=subprocess.PIPE, stderr=log, text=True, timeout=TL + 900)
    try:
        res = json.loads([l for l in pr.stdout.splitlines() if l.startswith("{")][-1])
    except Exception:  # noqa: BLE001
        res = {"status": f"crash rc={pr.returncode}"}
    inc = [[float(a), float(b)] for _, a, b in (l.split() for l in open(lf, errors="replace") if l.startswith("MIP-INC "))]
    with open(OUT, "a") as f:
        f.write(json.dumps({"name": name, "result": res, "inc": inc, "wall": round(time.time() - t0, 1), "at": time.strftime("%H:%M:%S")}) + "\n")
    print(name, res.get("status"), res.get("objective"), res.get("bound"), round(res.get("time") or 0, 1), flush=True)
