"""前処理の道筋の比べ (tickpre.md): 同じ .so で ENOMOTO_MIP_TICKFILL を変えた 2 つの腕を、根の前で止めて (ENOMOTO_MIP_DEBUG_PRETIME=stop) 回し、
前処理のログ ('MIP:' の行。小数 (秒・手間)・'ticks' の値を消したもの) と、前処理の後の大きさ (PRETIME の m・n・nnz・free) を突き合わせる。1T・種 1。
    python3 prepath.py <出力 jsonl> <問題,...> <python の置き場> <B の TICKFILL> <N の TICKFILL> [秒=600]
続きから回る。比べは tickpre_ana.py。"""
import json, os, re, subprocess, sys, time
from pathlib import Path
OUT, PROBS, PY, TB, TN = Path(sys.argv[1]), sys.argv[2].split(","), sys.argv[3], sys.argv[4], sys.argv[5]
TL = sys.argv[6] if len(sys.argv) > 6 else "600"
R = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(R / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
CACHE = Path("/home/user/es_coll/.miplib_cache") if Path("/home/user/es_coll/.miplib_cache").is_dir() else R / ".miplib_cache"
done = {(r["problem"], r["arm"]) for r in map(json.loads, OUT.read_text().splitlines())} if OUT.exists() else set()
NUM = re.compile(r"ticks [0-9.e+-]+|[0-9]+\.[0-9]+(e[+-]?[0-9]+)?|[0-9]+(\.[0-9]+)?e[+-]?[0-9]+")
for p in PROBS:
    mps = rb.fetch(p, CACHE)
    for arm, tf in (("B", TB), ("N", TN)):
        if (p, arm) in done:
            continue
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(PYTHONPATH=PY, OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_DEBUG_PRETIME="stop", ENOMOTO_MIP_TICKFILL=tf)
        t0 = time.time()
        r = subprocess.run([sys.executable, str(R / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", TL, "--threads", "1"],
                           cwd="/", env=env, capture_output=True, text=True, errors="replace")
        lines = [l for l in r.stderr.splitlines() if l.startswith("MIP:")]
        pt = next((l for l in r.stderr.splitlines() if l.startswith("PRETIME total")), "")
        size = {k: int(v) for k, v in re.findall(r" (m|n|nnz|free)=([0-9]+)", pt)}
        rec = {"problem": p, "arm": arm, "tickfill": tf, "size": size, "log": [NUM.sub("#", l) for l in lines], "pretime": pt, "wall": round(time.time() - t0, 2)}
        with open(OUT, "a") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        print(p, arm, size, len(lines), rec["wall"], flush=True)
