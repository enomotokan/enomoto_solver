"""../corecut_20261228/run.py の写し。環境変数 C2X の文字を ENOMOTO_MIP_CORE2=1l に足す。CORECUT の段 1 を回す: python run.py 結果.jsonl 秒 問題 [問題 ...]   (版は PYTHONPATH、1 スレッド・種 1・同時に 3 本まで)
問題名の後ろの @q1 は並べ替え (.miplib_cache/perm/問題_q1.mps)。診断の行 `CORECUT: {...}` を集めて 1 問 1 行にする。"""
import concurrent.futures as cf, gzip, json, os, subprocess, sys, threading
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]; OUT = D / sys.argv[1]; tl = float(sys.argv[2]); lk = threading.Lock()
(D / "logs").mkdir(exist_ok=True)
done = {json.loads(l)["problem"] for l in OUT.read_text().splitlines()} if OUT.exists() else set()


def one(name):
    if name in done:
        return
    p, _, q = name.partition("@"); f = WT / ".miplib_cache" / (f"perm/{p}_{q}.mps" if q else f"{p}.mps")
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_CORE2="1l" + os.environ.get("C2X", ""), ENOMOTO_MIP_REORDER="0")  # 並べ直しを切る: 既定だと元の並びと @q1 が同じ並びになる
    try:
        r = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(f), "--time-limit", str(tl), "--threads", "1"], cwd=WT, env=env, capture_output=True, text=True, timeout=2 * tl + 300)
        out = r.stdout + "\n" + r.stderr
    except subprocess.TimeoutExpired as e:
        out = "TIMEOUT\n" + (e.stderr or b"").decode(errors="replace")
    with gzip.open(D / "logs" / f"{name}.log.gz", "wt") as g:
        g.write(out)
    rec = [json.loads(l[9:].replace("NaN", "null").replace("inf", "1e300")) for l in out.splitlines() if l.startswith("CORECUT: ")]
    with lk, open(OUT, "a") as g:
        g.write(json.dumps(dict(problem=name, recs=rec, timeout=out.startswith("TIMEOUT"))) + "\n")
    print(name, len(rec), flush=True)


M = Path(subprocess.run(["git", "rev-parse", "--absolute-git-dir"], cwd=WT, capture_output=True, text=True).stdout.strip()) / "measuring"
M.write_text(f"pid {os.getpid()}\nwhat CORECUT 段 1\n")
try:
    with cf.ThreadPoolExecutor(3) as ex:
        list(ex.map(one, sys.argv[3:]))
finally:
    M.unlink(missing_ok=True)
