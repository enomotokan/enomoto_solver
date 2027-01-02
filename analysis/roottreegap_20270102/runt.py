"""自分の解の値から出した上下限を渡すと、木の終わりの下界・解・隙間が変わるか: python3 runt.py <種,…> <秒> <一時の置き場> → xtree.jsonl。1T を 4 本並べ。
1 段目: 種ごとに既定を 60 秒走らせ、解の値 U を取る。2 段目: U を行の伝播に通した上下限 (bndprop.py all) を問題に書き、def (元の問題)・bnd (書いた問題) を走らせる。最適値も打ち切り値も渡さない。
注意: bnd は U より悪い解を持てないので、解の側は def と同じ土俵ではない (60 秒分の情報を先にもらっている)。"""
import gzip, json, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from common import *; from shape import pct
SEED, TL, Q = sys.argv[1].split(","), sys.argv[2], Path(sys.argv[3]); W = Path("/home/user/es_rtgd"); O = D / "xtree.jsonl"
P = os.environ["RTG_P"].split(",") if "RTG_P" in os.environ else ["supportcase42", "neos-5195221-niemur", "blp-ic98", "neos-3216931-puriri", "app1-2", "50v-10", "milo-v12-6-r2-40-1", "sing44", "lotsize", "neos-4300652-rahue"]
def go(f, s, tl, tag):
    v = {x: y for x, y in os.environ.items() if not x.startswith("ENOMOTO_")} | {"OPENBLAS_NUM_THREADS": "1", "PYTHONPATH": str(W / "python"), "ENOMOTO_MIP_LOG": "1", "ENOMOTO_T_MIP_SEED": s, "ENOMOTO_MIP_THREADS": "1"}
    L = subprocess.run([sys.executable, str(W / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(f), "--time-limit", str(tl), "--threads", "1"], env=v, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace").stdout
    if tag: gzip.open(D / "logs" / f"xtree_{tag}.log.gz", "wt").write(L[-3000000:])
    return next((json.loads(l) for l in reversed(L.splitlines()) if l.startswith("{")), {})
def first(t):
    p, s = t; f = Q / f"xt_{p}_{s}.mps"; u = go(MAIN / ".miplib_cache" / f"{p}.mps", s, 60, None).get("objective")
    if u is not None: subprocess.run([sys.executable, str(D / "bndprop.py"), str(MAIN / ".miplib_cache" / f"{p}.mps"), repr(u + 1e-6 * max(1, abs(u))), str(f), "all"], capture_output=True)
    print("解", short(p), s, u, OPT[p], f.exists(), flush=True); return (p, s), u
def one(t):
    p, s, a = t; j = go(Q / f"xt_{p}_{s}.mps" if a == "bnd" else MAIN / ".miplib_cache" / f"{p}.mps", s, TL, f"{short(p)}_{a}_{s}"); b, o = j.get("bound"), j.get("objective"); z = OPT[p]; g = None if b is None or o is None else 100 * abs(o - b) / max(abs(o), 1e-10)
    r = dict(problem=p, seed=s, arm=a, U=U[p, s], tl=TL, status=j.get("status"), bound=b, obj=o, gap=g, nodes=j.get("nodes"), time=j.get("time")); open(O, "a").write(json.dumps(r, ensure_ascii=False) + "\n")
    print(short(p), s, a, r["status"], None if b is None else f"{pct(p, b):.1f}%", o, "隙間", None if g is None else round(g, 3), r["nodes"], r["time"], flush=True)
with ThreadPoolExecutor(4) as ex:
    U = dict(ex.map(first, [(p, s) for s in SEED for p in P]))
    list(ex.map(one, [(p, s, a) for k, s in enumerate(SEED) for i, p in enumerate(P) if U[p, s] is not None for a in (("def", "bnd") if (i + k) % 2 == 0 else ("bnd", "def"))]))
