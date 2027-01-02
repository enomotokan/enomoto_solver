"""打ち切り値の伝播で出した上下限を渡す (bndprop.py all) × 単体表の行の重みの比の上限を外す: python3 runx.py <種,…> <秒> <一時の置き場> → xroot.jsonl。根だけ、1T を 4 本並べ。
腕: def、inf (比の上限なし)、bnd (上下限を渡す)、bndinf (両方)、bndinfnovb (両方 + 変数上下限の置き換えを切る)。どの腕にも打ち切り値 (最適 + 1e-6) を渡す。順は組ごとに回す。済みは飛ばす。"""
import gzip, json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from common import *
SEED, TL, Q = sys.argv[1].split(","), sys.argv[2], Path(sys.argv[3]); W = Path("/home/user/es_rtgd"); O = D / "xroot.jsonl"; INF = {"ENOMOTO_RTG_WRATIO": "1e99"}
ARM = {"def": (0, {}), "inf": (0, INF), "bnd": (1, {}), "bndinf": (1, INF), "bndinfnovb": (1, INF | {"ENOMOTO_MIP_NO_VB": "1"})}
P = os.environ["RTG_P"].split(",") if "RTG_P" in os.environ else ["app1-2", "neos-4300652-rahue", "supportcase42", "nexp-150-20-8-5", "neos-2746589-doon", "neos-3216931-puriri", "blp-ic98", "50v-10", "milo-v12-6-r2-40-1", "lotsize", "sing44", "neos-5195221-niemur", "satellites2-60-fs"]
def cut(p): return OPT[p] + 1e-6 * max(1, abs(OPT[p]))
def one(t):
    p, s, a = t; b, e = ARM[a]; f = Q / f"xb_{p}.mps" if b else MAIN / ".miplib_cache" / f"{p}.mps"
    v = {x: y for x, y in os.environ.items() if not x.startswith("ENOMOTO_")} | {"OPENBLAS_NUM_THREADS": "1", "PYTHONPATH": str(W / "python"), "ENOMOTO_MIP_LOG": "1", "ENOMOTO_MIP_DEBUG_SEP": "1", "ENOMOTO_T_MIP_SEED": s, "ENOMOTO_MIP_THREADS": "1", "ENOMOTO_MIP_NODE_LIMIT": "1", "ENOMOTO_MIP_CUTOFF": repr(cut(p)), "ENOMOTO_MIP_CUTOFF_USER_TREE": "1"} | e
    L = subprocess.run([sys.executable, str(W / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(f), "--time-limit", TL, "--threads", "1"], env=v, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace").stdout
    gzip.open(D / "logs" / f"xroot_{short(p)}_{a}_{s}.log.gz", "wt").write(L); L = L.splitlines(); j = next((json.loads(l) for l in reversed(L) if l.startswith("{")), {}); u = c = n = 0
    for l in L:
        if "submip false" in l and (m := re.search(r"SEP tableau .*?cands (\d+) \(rows (\d+) of (\d+)", l)): n += int(m[1]); u += int(m[2]); c += int(m[3])
    r = dict(problem=p, seed=s, arm=a, status=j.get("status"), bound=j.get("bound"), time=j.get("time"), nodes=j.get("nodes"), used=u, cand=c, tabcuts=n); open(O, "a").write(json.dumps(r, ensure_ascii=False) + "\n")
    print(short(p), s, a, r["status"], r["bound"], None if r["bound"] is None else f"{pct(p, r['bound']):.1f}%", f"行 {u}/{c} 候補 {n}", r["time"], flush=True)
from shape import pct
done = {(r["problem"], r["seed"], r["arm"]) for r in map(json.loads, open(O))} if O.exists() else set(); J = []
for p in P:
    f = Q / f"xb_{p}.mps"
    if not f.exists(): subprocess.run([sys.executable, str(D / "bndprop.py"), str(MAIN / ".miplib_cache" / f"{p}.mps"), repr(cut(p)), str(f), "all"], capture_output=True)
for k, s in enumerate(SEED):
    for i, p in enumerate(P):
        a = list(ARM); q = (i + k) % len(a); J += [(p, s, x) for x in a[q:] + a[:q] if (p, s, x) not in done]
with ThreadPoolExecutor(4) as ex: list(ex.map(one, J))
