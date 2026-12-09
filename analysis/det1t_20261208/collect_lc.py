"""LINLEARN の門の 4 つの区間の、壁時計と数を集める (LinClock の重みの当てはめ用):
python analysis/det1t_20261208/collect_lc.py 名前 スレッド数 秒 [環境変数=値 ...]
P58 (analysis/lcggain_20261208/p58.json) を、種 1・ENOMOTO_MIP_DET1T=onilk (壁時計、今の LINLEARN の動き)・診断 ENOMOTO_MIP_LINCLOCK_DIAG=1 で
1 回ずつ解き、標準エラーの LINCLOCK: の行 (スレッドごとの通算) を、スレッドごとの最後の行で足して lc_<名前>.jsonl に 1 問 1 行で残す
({problem, threads, status, time, sec: [[壁時計の ns, 数 1, 数 2] × 4]})。区間は 0 線形の解析 (lin)、1 線形の伝播 (tight)、
2 節の伝播 (rewatch, scan)、3 節の解析 (anal, expl)。途中から続きを回せる。"""
import json, os, re, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
name, th, tl = sys.argv[1], sys.argv[2], sys.argv[3]
extra = dict(a.split("=", 1) for a in sys.argv[4:])
P58 = json.loads((WT / "analysis/lcggain_20261208/p58.json").read_text())
OUT = D / f"lc_{name}.jsonl"
done = {json.loads(l)["problem"] for l in open(OUT)} if OUT.exists() else set()
pat = re.compile(r"LINCLOCK: (ThreadId\(\d+\)) (.*)")
for p in P58:
    if p in done:
        continue
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENOMOTO_MIP_THREADS=th, ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_DET1T="onilk", ENOMOTO_MIP_LINCLOCK_DIAG="1")
    env.update(extra)
    try:
        r = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(rb.fetch(p, WT / ".miplib_cache")), "--time-limit", tl, "--threads", th],
                           cwd=WT, env=env, capture_output=True, text=True, timeout=float(tl) * 4 + 300)
        res = json.loads([l for l in r.stdout.splitlines() if l.startswith("{")][-1])
        last = {}
        for l in r.stderr.splitlines():
            m = pat.match(l)
            if m:
                last[m.group(1)] = [[int(x) for x in t.split(":")[1:]] for t in m.group(2).split()]
    except Exception as e:  # noqa: BLE001
        res = {"status": f"error {str(e)[:80]}", "time": None}; last = {}
    sec = [[sum(v[s][i] for v in last.values()) for i in range(3)] for s in range(4)]
    with open(OUT, "a") as f:
        f.write(json.dumps({"problem": p, "threads": int(th), "status": res["status"], "time": res.get("time"), "sec": sec}) + "\n")
    print(p, th, res["status"], sec, flush=True)
