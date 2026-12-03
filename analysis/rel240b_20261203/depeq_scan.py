"""分担 K の問題で、既定 (DEPDROP=s) の従属な等式を探す段 (DEPEQ) の秒を測る: python analysis/rel240b_20261203/depeq_scan.py K [--tl 600]
(HEAD5 の依頼、2026-12-03: d19f4afa3 の DEPEQ は期限を見ずに長く回ることがある。square47 4T・60 秒でこの段だけ約 300 秒。直しは FinV)。
計測の行にはログがないので、計測の後に同じ台・同じ版で、問題ごとに前処理と対称性の探しの後で止める走らせ (1 スレッド、ENOMOTO_MIP_LOG=1) を
1 回し、`MIP: DEPEQ: ... (秒s, work ...)` の秒を拾う (DEPEQ は 1 本のスレッドで回るので、4 スレッドの回でも同じ秒とみる)。
行: {"problem", "depeq_secs": [秒, ...] (出た順、再スタートの分も), "pre_secs", "rc"} を depeq_sK.jsonl に足す。止めても同じコマンドで続きから回る。
summ.py が depeq_s*.jsonl を読み、DEPEQ の秒が大きい回に印を付け、その回を除いた比も出す。"""
import json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
k = int(sys.argv[1])
TL = float(sys.argv[sys.argv.index("--tl") + 1]) if "--tl" in sys.argv else 600.0
probs = list(dict.fromkeys(p for p, _, _, _ in json.loads((D / "shards.json").read_text())["shards"][k]))
out = D / f"depeq_s{k}.jsonl"
done = {json.loads(l)["problem"] for l in out.read_text().splitlines() if l.strip()} if out.exists() else set()
for p in probs:
    if p in done: continue
    mps = rb.fetch(p, WT / ".miplib_cache")
    env = {kk: v for kk, v in os.environ.items() if not kk.startswith("ENOMOTO_")}
    env.update(ENOMOTO_MIP_DEBUG_STOP_AFTER_SYM="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1")
    t0 = time.time()
    try:
        r = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", "1"],
                           cwd=WT, env=env, capture_output=True, text=True, timeout=TL + 1800)
        secs, rc = [float(x) for x in re.findall(r"MIP: DEPEQ: .*?\(([\d.]+)s, work", r.stderr)], r.returncode
    except subprocess.TimeoutExpired:
        secs, rc = [], "timeout"
    rec = {"problem": p, "depeq_secs": secs, "pre_secs": round(time.time() - t0, 1), "rc": rc}
    with open(out, "a") as f:
        f.write(json.dumps(rec) + "\n")
    print(json.dumps(rec), flush=True)
