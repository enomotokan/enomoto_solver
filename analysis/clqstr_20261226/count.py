"""clqstr (HEAD5 12-26 04:07): 「クリークの行を一度弱めてから強める」カットの数え (診断 ENOMOTO_MIP_DIAG_CLQSTR=stop、src/mip/clqstr.rs)。
根の LP の直後と根のカットが止まった時点の CLQSTR の行を res.jsonl に残し、根の終わりでプロセスを止める。1T・種 1・上限 900 秒・直列。
python3 count.py [問題 ...] (既定は依頼の問題 + P58)。続きから回る。
CLQSTR_LONG=1 なら下界の腕を 10 ラウンドでなく 60 秒か破れがなくなるまで回し、reslong.jsonl に残す。"""
import atexit, json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; W = D.parents[1]; LONG = "long" if os.environ.get("CLQSTR_LONG") else ""; OUT = D / f"res{LONG}.jsonl"; TL = 900
P58 = json.load(open(W / "analysis/lcggain_20261208/p58.json"))
Q = "savsched1 neos-960392 sorrell3 irish-electricity neos8 mzzv11 mzzv42z nursesched-sprint02 nursesched-medium-hint03".split()
P = sys.argv[1:] or Q + [p for p in P58 if p not in Q]
done = {json.loads(l)["p"] for l in open(OUT)} if OUT.exists() else set()
sys.path.insert(0, str(W / "scripts")); import run_miplib_benchmark as rb
SRC = subprocess.run(["git", "-C", str(W), "rev-parse", "--short=10", "HEAD"], capture_output=True, text=True).stdout.strip()
M = W / ".git/measuring"; M.write_text(f"pid {os.getpid()}\nwhat clqstr\n"); atexit.register(lambda: M.unlink(missing_ok=True))
for p in P:
    if p in done: continue
    f = rb.fetch(p, W / ".miplib_cache")
    e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | {"OPENBLAS_NUM_THREADS": "1", "PYTHONPATH": str(W / "python"), "ENOMOTO_MIP_THREADS": "1", "ENOMOTO_T_MIP_SEED": "1", "ENOMOTO_MIP_DIAG_CLQSTR": "stop" + LONG}
    t = time.time()
    try: q = subprocess.run([sys.executable, str(W / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(f), "--time-limit", str(TL), "--threads", "1"], env=e, capture_output=True, text=True, errors="replace", timeout=2 * TL + 1200); o, rc = q.stdout + "\n" + q.stderr, q.returncode
    except subprocess.TimeoutExpired as x: o, rc = ((x.stdout or b"") + (x.stderr or b"")).decode(errors="replace"), "timeout"
    L = [json.loads(l[7:]) for l in o.splitlines() if l.startswith("CLQSTR {")]
    m = re.search(r'^\{"status.*$', o, re.M)
    r = {"p": p, "src": SRC, "wall": round(time.time() - t, 1), "rc": rc, "diag": L, "end": json.loads(m[0]) if m else None}
    if len(L) < 2 and not m: r["tail"] = o[-500:]
    with open(OUT, "a") as g: g.write(json.dumps(r) + "\n")
    print(p, r["wall"], rc, [(d["at"], d["all"][:2], d["row_new_all"]) for d in L], flush=True)
print("全部終わり")
