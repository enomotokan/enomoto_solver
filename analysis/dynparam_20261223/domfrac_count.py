"""候補 R (支配された 0-1 列の固定の閾値 `ENOMOTO_T_MIP_DOMCOL_MIN_FRAC` 0.1) の当たる頻度を数える (J2UA、2026-12-23)。
python3 domfrac_count.py <作業木> <出力.jsonl> [秒 (既定 20)] [閾値 ...]
P58 の各問題を 1T で短く解き、ログの支配の固定の行 (前処理の前の INTSING o の回と、前処理の中の回) を拾う。閾値ごとに 1 回ずつ回す
(既定は 0.05・0.1・0.2 = half・def・dbl)。判断 (採る・捨てる) が閾値で変わる回を数えるため。振る舞いは変えない (閾値の環境変数だけ)。
1T、OPENBLAS_NUM_THREADS=1、ENOMOTO_T_MIP_SEED=1。続きから回る (問題・閾値で重複を見る)。"""
import json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]
WT = Path(sys.argv[1]); OUT = Path(sys.argv[2])
TL = float(sys.argv[3]) if len(sys.argv) > 3 else 20.0
FRACS = [float(x) for x in sys.argv[4:]] or [0.05, 0.1, 0.2]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
P58 = json.load(open(D / "domfrac_p58.json"))
done = {(r["problem"], r["frac"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
SRC = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=10", "HEAD"], capture_output=True, text=True).stdout.strip()
PAT = re.compile(r"dominated binar|dominated binary fixings")
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env0.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(WT / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1")
for p in P58:
    for fr in FRACS:
        if (p, fr) in done: continue
        mps = rb.fetch(p, MAIN / ".miplib_cache")
        env = dict(env0); env["ENOMOTO_T_MIP_DOMCOL_MIN_FRAC"] = repr(fr)
        t0 = time.time()
        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", "1"],
                            cwd="/", env=env, capture_output=True, text=True)
        lines = [l.strip() for l in pr.stderr.splitlines() if PAT.search(l)]
        with open(OUT, "a") as f:
            f.write(json.dumps({"problem": p, "frac": fr, "tl": TL, "src": SRC, "lines": lines, "wall": round(time.time() - t0, 1)}, ensure_ascii=False) + "\n")
        print(p, fr, len(lines), flush=True)
