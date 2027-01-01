"""前処理の秒の増え: python3 presec.py 版の場所 回数 [問題...] → presec.jsonl。P58 の前処理だけを、なし・ありを交互に直列で回し (1T)、前処理の書き出しの秒 (H の行) を比べる。問題ごとに回数の最小を取る。"""
import atexit, json, os, re, subprocess, sys, tempfile
from pathlib import Path
D = Path(__file__).resolve().parent; W = D.parents[1]; pkg, n = sys.argv[1], int(sys.argv[2]); P = sys.argv[3:]
if not P: P = json.load(open(W / "analysis/lcggain_20261208/p58.json")); P = [x if isinstance(x, str) else x["problem"] for x in (P if isinstance(P, list) else P.get("p58") or list(P))]
MK = Path(subprocess.run(["git", "-C", str(D), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()) / "measuring"; MK.exists() and Path("/proc/" + MK.read_text().split()[1]).exists() and sys.exit("計測中の印があるので始めない: " + MK.read_text()); MK.write_text(f"pid {os.getpid()}\nwhat congfix presec\n"); atexit.register(lambda: MK.unlink(missing_ok=True))
O = open(D / "presec.jsonl", "w"); A = {"0": 0.0, "1": 0.0}; cf = 0.0
for p in P:
    t = {"0": [], "1": []}; c = []
    for k in range(n):
        for a in ("01" if k % 2 == 0 else "10"):
            f = tempfile.mktemp(prefix=f"ps_{p}_"); env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(OPENBLAS_NUM_THREADS="1", PYTHONPATH=pkg, ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_CONGFIX=a, ENOMOTO_MIP_DIAG_PREDUMP=f)
            q = subprocess.run([sys.executable, str(W / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(W / ".miplib_cache" / f"{p}.mps"), "--time-limit", "60", "--threads", "1"], env=env, capture_output=True, text=True, errors="replace", cwd="/")
            if not os.path.exists(f): continue
            h = next(l for l in open(f) if l.startswith("H")).split(); os.unlink(f); t[a].append(float(h[5]))
            if a == "1": c.append(sum(map(float, re.findall(r"CONGFIX: \w+ rows .*\(([\d.]+)s\)", q.stdout + q.stderr))))
    if not t["0"] or not t["1"]: print(p, "前処理の書き出しなし"); continue
    r = dict(problem=p, off=min(t["0"]), on=min(t["1"]), cf=min(c)); O.write(json.dumps(r) + "\n"); A["0"] += r["off"]; A["1"] += r["on"]; cf += r["cf"]
    if r["cf"] > 0.005 * r["off"]: print(p, r, "CONGFIX の割合 %.2f%%" % (100 * r["cf"] / max(r["off"], 1e-9)))
print("合計 なし %.3f あり %.3f (比 %.4f)、CONGFIX の段の秒 %.4f (%.3f%%)" % (A["0"], A["1"], A["1"] / A["0"], cf, 100 * cf / A["0"]))
