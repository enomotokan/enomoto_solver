"""CONGFIX なし (d、`=0`。2027-01-01 までの既定) と CONGFIX=1 (c) を交互に走らせる: python3 run.py 版の python の場所 札 スレッド 秒 並列 並べ(1,2,3 は種 1〜3、q1・q2 は行・列の並べ替え) 問題... → <札>.jsonl と logs/。
並列 1 のときだけ秒を読む (計測中の印を置く)。並列 > 1 は道筋の照合用で、秒は読まない。相対ギャップ 1e-4。済んだ組は飛ばす。c の値は環境変数 CF (なければ 1)。環境変数 ARMS で腕を選ぶ (d 既定・a = all・g = 1)。a4・a1・p58・c4・d4・b4〜b6 は割合の条件を足す前の版の `1` (いまの `all`)。"""
import atexit, gzip, json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; W = D.parents[1]; pkg, tag, th, tl, par, var = sys.argv[1:7]; P = sys.argv[7:]; (D / "logs").mkdir(exist_ok=True); O = D / f"{tag}.jsonl"
if P == ["P58"]: P = json.load(open(W / "analysis/lcggain_20261208/p58.json")); P = [x if isinstance(x, str) else x["problem"] for x in (P if isinstance(P, list) else P.get("p58") or list(P))]
done = {(r["problem"], r["var"], r["arm"]) for r in map(json.loads, open(O))} if O.exists() else set()
if par == "1":
    MK = Path(subprocess.run(["git", "-C", str(D), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()) / "measuring"; MK.exists() and Path("/proc/" + MK.read_text().split()[1]).exists() and sys.exit("計測中の印があるので始めない: " + MK.read_text()); MK.write_text(f"pid {os.getpid()}\nwhat congfix {tag}\n"); atexit.register(lambda: MK.unlink(missing_ok=True))
V = dict(d="0", c=os.environ.get("CF", "1"), a="all", g="1", t="top", n="count"); ARMS = os.environ.get("ARMS", "dc")
def one(p, v, arm):
    if (p, v, arm) in done: return
    mps = W / ".miplib_cache" / f"{p}.mps"; e = dict(ENOMOTO_T_MIP_SEED=v)
    if v[0] == "q": mps = W / ".miplib_cache" / f"{p}.{v}.mps"; e = dict(ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_REORDER="0")
    env = {k: x for k, x in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(OPENBLAS_NUM_THREADS="1", PYTHONPATH=pkg, ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_REL_GAP="1e-4", ENOMOTO_MIP_THREADS=th) | e | (dict(ENOMOTO_MIP_CONGFIX=V[arm]) if V[arm] else {})
    try: q = subprocess.run([sys.executable, str(W / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", tl, "--threads", th], env=env, capture_output=True, text=True, errors="replace", cwd="/", timeout=float(tl) * 1.5 + 120); o = q.stdout + q.stderr; rc = q.returncode
    except subprocess.TimeoutExpired: o, rc = "", "timeout"
    r = next((json.loads(l) for l in reversed(o.splitlines()) if l.startswith("{")), dict(status="crash", rc=rc)); r.pop("warn", None)
    cf = [tuple(map(int, m)) for m in re.findall(r"CONGFIX: \w+ rows \d+ fixed (\d+) tightened (\d+) congs \d+ must (\d+)", o)]; pre = re.findall(r"^Presolve: .*\(([\d.]+)s\)", o, re.M)
    r |= dict(problem=p, var=v, arm=arm, th=th, tl=float(tl), pre=float(pre[0]) if pre else None, cf=[sum(c[k] for c in cf) for k in range(3)], cfinf=o.count("infeasible true work"), used=len(re.findall(r"CONGFIX: \w+ rows", o)) - o.count("dropped:") - len(re.findall(r"fixed 0 tightened 0 congs \d+ must 0 infeasible false", o)), cfsec=round(sum(map(float, re.findall(r"CONGFIX: .*\(([\d.]+)s\)", o))), 4))
    gzip.open(D / "logs" / f"{tag}_{p}_{v}_{arm}.log.gz", "wt").write(o); open(O, "a").write(json.dumps(r) + "\n"); print(p, v, arm, *(r.get(k) for k in ("status", "time", "objective", "bound", "nodes", "cf")), flush=True)
def pair(a):
    p, k, v = a
    for i in range(len(ARMS)): one(p, v, ARMS[(i + k) % len(ARMS)])  # 組ごとに始めの腕を回す
with ThreadPoolExecutor(int(par)) as ex: list(ex.map(pair, [(p, k + n, v) for k, v in enumerate(var.split(",")) for n, p in enumerate(P)]))
