"""腕を並べて解く: python3 run.py <出力.jsonl> <秒> <スレッド> <並列> <腕,..> <並び,..> <問題,.. | 一覧のファイル>
腕: def・def2 = 既定、ほかは 名=設定 の形 (ENOMOTO_MIP_ を略し + でつなぐ。T.名 は ENOMOTO_T_MIP_。例 g=GRPACT:brc、ge=GRPACT:be+EQACT:1)。並び: s1〜 = 元の並びで種 1〜、q1〜 = 並べ替え (種 1)。
q の並びでは両腕に REORDER=0 (reform_20261229 の決まり)。1 つの (問題, 並び) の中で腕を続けて回し、腕の順は (問題, 並び) ごとに回す。並列 1 のときは計測中の印を置く。済んだ組は飛ばす。
動かすのは /home/user/grp/v/python (ビルドの写し。版は /home/user/grp/v/VERSION)。問題の終わったところで /home/user/grp/PAUSE があれば待つ (push のため)。"""
import atexit, gzip, json, os, re, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
H = Path(__file__).resolve().parent; W = H.parents[1]; G = Path("/home/user/grp"); out, TL, T, K = Path(sys.argv[1]), sys.argv[2], sys.argv[3], int(sys.argv[4])
arms = dict((a.split("=", 1) + [""])[:2] for a in sys.argv[5].split(",")); qs = sys.argv[6].split(","); P = Path(sys.argv[7]).read_text().split() if Path(sys.argv[7]).is_file() else sys.argv[7].split(",")
LG = G / "logs" / out.stem; LG.mkdir(parents=True, exist_ok=True); L = threading.Lock(); MK = W / ".git/measuring"; VD = Path(os.environ.get("GRPV", G / "v")); V = (VD / "VERSION").read_text().strip()
def mark(on):
    if K == 1: MK.write_text(f"pid {os.getpid()}\nwhat grpact run\n") if on else MK.unlink(missing_ok=True)
atexit.register(mark, False); mark(True)
base = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(VD / "python"), ENOMOTO_MIP_LOG="1")
def mps(p, q):
    f = W / f".miplib_cache/{p}.mps"
    if q[0] == "s": return f
    g = G / f"perm/{p}__{q}.mps"
    if not g.exists(): subprocess.run([sys.executable, "-I", str(W / "analysis/frac_20261226/permute_mps.py"), str(f), str(g) + ".part", q[1:]], check=True); os.rename(str(g) + ".part", g)
    return g
def one(j):
    p, q, a = j
    if (G / "PAUSE").exists():
        mark(False)
        while (G / "PAUSE").exists(): time.sleep(2)
        mark(True)
    env = base | {("ENOMOTO_T_MIP_" + k[2:] if k[:2] == "T." else "ENOMOTO_MIP_" + k): v for k, v in (x.split(":") for x in arms[a].split("+") if x)} | (dict(ENOMOTO_T_MIP_SEED=q[1:]) if q[0] == "s" else dict(ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_REORDER="0"))
    try: r = subprocess.run([sys.executable, str(W / "analysis/rel240g_20261228/worker.py"), "ours", str(mps(p, q)), TL, T, "1e-4"], env=env, capture_output=True, text=True, errors="replace", cwd="/", timeout=float(TL) + 120); e, o, rc = r.stderr, r.stdout, r.returncode
    except subprocess.TimeoutExpired as x: e, o, rc = (x.stderr or b"").decode(errors="replace"), "", "hang"
    d = next((json.loads(l) for l in reversed(o.splitlines()) if l.startswith("{")), dict(status="crash", rc=rc, err=e[-300:])); f = lambda s: re.findall(s, e)
    with gzip.open(LG / f"{p}_{q}_{a}_t{T}.log.gz", "wt") as g: g.write("\n".join(l[:400] for l in e.splitlines()))
    k = f(r"MIP: TICKS cpu ([\d.]+) total"); x = f(r"MIP: root LP (-?[\d.]+e-?\d+) \("); y = f(r"MIP: cut loop done: .*? obj (-?[\d.e+-]+) -> (-?[\d.e+-]+)"); z = f(r"MIP: root LP size: rows (\d+), free columns (\d+), nonzeros (\d+)")
    d = dict(p=p, q=q, arm=a, T=int(T), tl=float(TL), set=arms[a], ver=V) | d | dict(work=float(k[-1]) if k else None, lp=float(x[0]) if x else None, cut=float(y[0][1]) if y else None, size=[int(v) for v in z[0]] if z else None, grp=[l[12:] for l in (lambda v: v[:5] + v[5:][-1:])(f(r"MIP: GRPACT .*"))])
    with L: open(out, "a").write(json.dumps(d) + "\n"); print(p, q, a, d["status"], d.get("objective"), d.get("bound"), d.get("nodes"), round(d.get("time") or 0, 1), d["work"], flush=True)
done = {(r["p"], r["q"], r["arm"]) for r in map(json.loads, open(out))} if out.exists() else set(); J = []
for i, p in enumerate(P):
    for k, q in enumerate(qs): A = list(arms); s = (i + k) % len(A); J += [(p, q, a) for a in A[s:] + A[:s] if (p, q, a) not in done]
with ThreadPoolExecutor(K) as ex: list(ex.map(one, J))
print("RUNDONE", flush=True)
