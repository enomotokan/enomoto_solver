"""STARTMAP の数えと計測 (続きから回る): python3 run.py python の置き場 出力.jsonl 並列 秒 スレッド 並び(x1,q1,q2) 腕(on | off,on) 問題... (@p58 @bench @ファイル.json)
腕が 2 つのときは (問題, 並び) ごとに続けて回し、先に回す側を交互に替える。種は 1。kept・still は STARTMAP の行の数 (主 / サブ MIP)、drop は開始解を捨てた行の数 (主だけ)、
rss は子の最大の実メモリ (MB)、polish は磨き直しの行。ログは出力の置き場/log に gzip で残す"""
import gzip, json, os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
R = Path("/home/user/enomoto_solver"); sys.path.insert(0, str(R / "scripts"))
import run_miplib_benchmark as rb
py, out, par, lim, th = sys.argv[1], Path(sys.argv[2]), int(sys.argv[3]), sys.argv[4], sys.argv[5]
sets = json.load(open(R / "analysis/pairrow_20261225/sets.json")); C = R / ".miplib_cache"
g = lambda a: json.load(open(a[1:])) if a.endswith(".json") else sets[a[1:]] if a[0] == "@" else [a]
P = list(dict.fromkeys(q for a in sys.argv[8:] for q in g(a)))
done = {(d["p"], d["v"], d["t"], d["lim"], d["arm"]) for d in map(json.loads, open(out))} if out.exists() else set()
L = out.parent / "log"; L.mkdir(exist_ok=True)
RSS = "import subprocess,sys,resource;r=subprocess.run(sys.argv[1:]).returncode;print('MAXRSS_KB',resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,flush=True);sys.exit(r if r>=0 else 128-r)"
def mps(p, v):
    f = Path(rb.fetch(p, C))
    if v == "x1": return f
    q = C / f"{p}__{v}.mps"
    if not q.exists():
        t = q.with_suffix(".tmp"); subprocess.run([sys.executable, "-I", str(R / "analysis/frac_20261226/permute_mps.py"), str(f), str(t), v[1:]], check=True, capture_output=True); t.rename(q)
    return q
def run(p, v, arm):
    if (p, v, th, lim, arm) in done: return
    env = {k: x for k, x in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=py, ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS=th)
    if arm == "on": env["ENOMOTO_MIP_STARTMAP"] = "1"
    f = mps(p, v); t = time.time()
    try:
        q = subprocess.run([sys.executable, "-c", RSS, sys.executable, str(R / "analysis/viagg_20261226/solve1.py"), str(f), lim, th], env=env, cwd=R, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", timeout=float(lim) * 2 + 300)
        log, rc = q.stdout, q.returncode
    except subprocess.TimeoutExpired as e: log, rc = (e.stdout or b"").decode(errors="replace"), "timeout"
    with gzip.open(L / f"{p}_{v}_{th}_{lim}_{arm}.txt.gz", "wt") as h: h.write(log)
    n = lambda pat: len(re.findall(pat, log, re.M)); r = re.findall(r"^RESULT (.*)$", log, re.M); m = re.findall(r"^MAXRSS_KB (\d+)", log, re.M)
    d = dict(p=p, v=v, t=th, lim=lim, arm=arm, rc=rc, wall=round(time.time() - t, 2), res=json.loads(r[-1]) if r else None, rss=int(m[-1]) // 1024 if m else None,
             kept=[n(r"STARTMAP:.*; kept"), n(r"STARTMAP \(sub-MIP\):.*; kept")], still=[n(r"STARTMAP:.*still"), n(r"STARTMAP \(sub-MIP\):.*still")],
             drop=n(r"start solution is not feasible in the presolved problem; dropped"), restart=n(r"^MIP: restart \d+ \("), polish=n("POLISH_ROOT"), panic=n("panicked"), fail=n("root LP failed"))
    if not r: d["tail"] = log[-300:]
    with open(out, "a") as h: h.write(json.dumps(d, ensure_ascii=False) + "\n")
J = [(k, p, v) for k, (v, p) in enumerate((v, p) for v in sys.argv[6].split(",") for p in P)]
def one(j):
    k, p, v = j; A = sys.argv[7].split(",")
    while (out.parent / "pause").exists(): (out.parent / "paused").touch(); time.sleep(1)  # push の間だけ組の切れ目で待つ
    (out.parent / "paused").unlink(missing_ok=True)
    try:
        for a in (A if k % 2 == 0 else A[::-1]): run(p, v, a)
    except Exception as e: print(p, v, repr(e)[:300], flush=True)
with ThreadPoolExecutor(par) as ex: list(ex.map(one, J))
