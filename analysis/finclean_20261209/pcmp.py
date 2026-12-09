"""P (MIPLIB 58 問、analysis/cbcimpl_20261029/probs.py) × スレッド (環境変数 PC_THREADS、既定 1) × 種 (PC_SEEDS、既定 1) × 60 秒で、
同じビルド (/home/user/es_ns) の設定を比べる: python pcmp.py → res_p.jsonl に足す (途中から再開できる)。
- off: 既定 (どちらも切)
- F: `ENOMOTO_MIP_FINCLEAN=1` (仕上げの片付け)
- G: `ENOMOTO_MIP_GCUTTIGHT=1` (カットの締め直し)
- FG: 両方 (PC_CFGS で選ぶ。既定 off,F,G)
同じ (問題, スレッド, 種) の設定は続けて解き、順は問題ごとに回す。ENOMOTO_MIP_LOG=1 で解き、標準エラーの `MIP: FINCLEAN:`・`MIP: GCUTTIGHT` の行を
行の diag に残す (道筋は変えない)。外から上限 + 300 秒で止める (止めたら status killed)。"""
import json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts")); sys.path.insert(0, str(D.parent / "cbcimpl_20261029"))
import run_miplib_benchmark as rb  # noqa: E402
from probs import PROBS  # noqa: E402
TL = 60
SO = "/home/user/es_ns"
ALL = {"off": {}, "F": {"ENOMOTO_MIP_FINCLEAN": "1"}, "G": {"ENOMOTO_MIP_GCUTTIGHT": "1"}, "FG": {"ENOMOTO_MIP_FINCLEAN": "1", "ENOMOTO_MIP_GCUTTIGHT": "1"}}
names = os.environ.get("PC_CFGS", "off,F,G").split(",")
THS = [int(t) for t in os.environ.get("PC_THREADS", "1").split(",")]
SEEDS = [int(s) for s in os.environ.get("PC_SEEDS", "1").split(",")]
OUT = D / os.environ.get("PC_OUT", "res_p.jsonl")
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        if l.strip():
            r = json.loads(l); done.add((r["problem"], r["cfg"], r["threads"], r["seed"]))
for sd in SEEDS:
    for i, p in enumerate(PROBS):
        for th in THS:
            k = (i + th + sd) % len(names)
            for c in names[k:] + names[:k]:
                if (p, c, th, sd) in done:
                    continue
                mps = rb.fetch(p, WT / ".miplib_cache")
                env = {kk: v for kk, v in os.environ.items() if not kk.startswith("ENOMOTO_")}
                env.update({"ENOMOTO_MIP_THREADS": str(th), "ENOMOTO_T_MIP_SEED": str(sd), "ENOMOTO_MIP_LOG": "1", "PYTHONPATH": f"{SO}/python", **ALL[c]})
                t0 = time.time()
                diag = []
                try:
                    pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", str(th)],
                                        cwd=WT, env=env, capture_output=True, text=True, timeout=TL + 300)
                    res = [l for l in pr.stdout.splitlines() if l.startswith("{")]
                    result = json.loads(res[-1]) if res else {"status": "crash", "stderr": pr.stderr[-500:]}
                    diag = [l.strip()[:600] for l in pr.stderr.splitlines() if l.startswith(("MIP: FINCLEAN:", "MIP: GCUTTIGHT"))]
                    if len(diag) > 60:
                        diag = diag[:20] + diag[-40:]
                except subprocess.TimeoutExpired:
                    result = {"status": "killed"}
                result.pop("trace", None)
                row = {"problem": p, "cfg": c, "threads": th, "seed": sd, "tl": TL, "wall": round(time.time() - t0, 1), "result": result, "diag": diag, "so": SO}
                with open(OUT, "a") as f:
                    f.write(json.dumps(row) + "\n")
                print(p, c, th, sd, result.get("status"), result.get("time"), result.get("objective"), row["wall"], len(diag), flush=True)
