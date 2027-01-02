"""2 つの版の道筋 (1T・種 1) が同じかを見る: python3 same.py <版 A の python> <版 B の python> <秒> <並列> <問題一覧>
解けた問題は節の数・目的値・下界がちょうど同じか。時間切れの問題は時計で切れるので、途中の解の列 (目的値) の共通の長さまでが同じかだけを見る。"""
import json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
A, B, tl, par, lst = sys.argv[1:6]
def one(a):
    v, p = a
    env = dict(os.environ, PYTHONPATH=v, OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1")
    r = subprocess.run(["python3", "analysis/rel240g_20261228/worker.py", "ours", f".miplib_cache/{p}.mps", tl, "1", "1e-4"], capture_output=True, text=True, env=env, errors="replace")
    o = [l for l in r.stdout.splitlines() if l.startswith("{")]
    inc = re.findall(r"new incumbent\S* (?:obj\S* )?(-?[\d.]+(?:e[-+]?\d+)?)", r.stderr)
    return (json.loads(o[-1]) if o else {"status": "失敗"}), inc
ps = [l.split()[0] for l in open(lst) if l.strip()]
ps = [p for p in ps if os.path.exists(f".miplib_cache/{p}.mps")]
with ThreadPoolExecutor(int(par)) as ex: R = list(ex.map(one, [(v, p) for p in ps for v in (A, B)]))
n = {}
for k, p in enumerate(ps):
    (a, ia), (b, ib) = R[2 * k], R[2 * k + 1]
    if a["status"] == b["status"] == "optimal":
        t = "一致" if all(a[x] == b[x] for x in ("nodes", "objective", "bound")) else "違う"
    else:
        m = min(len(ia), len(ib)); t = "時間切れ・途中まで一致" if ia[:m] == ib[:m] and a["status"] == b["status"] else "時間切れ・違う"
    n[t] = n.get(t, 0) + 1
    if t != "一致": print(p, t, *[(x["status"], x.get("nodes"), x.get("objective"), x.get("bound")) for x in (a, b)], len(ia), len(ib))
print(n)
