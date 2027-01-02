"""根のカットの終わりの下界を腕ごとに比べる (1T・種 1、並列なので秒は目安): python3.13 rootcmp.py 作業所 秒 並列 腕[,腕..] @used|@hold|問題... → rootcmp.jsonl (済みは飛ばす)。
腕: base = 既定、form = ENOMOTO_MIP_FORMUP=all (特別な手の和)、cap1・capf・cap1f・capa = ENOMOTO_MIP_CAPAGG (ループの中・前・両方・後)、capaf = 前と後、`m` つき = 手間の決め方 (capam・capafm)、g・g2 = ENOMOTO_MIP_FORMUP (手 g をループの前・後)。PYTHONPATH で版を選び、環境 VER で版の名前を書く。"""
import json, os, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; R = D.parents[1]; W, TL, J, arms = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4].split(","); F = D / "rootcmp.jsonl"; V = os.environ.get("VER", "")
ARM = dict(base={}, form=dict(ENOMOTO_MIP_FORMUP="all"), cap1=dict(ENOMOTO_MIP_CAPAGG="1"), capf=dict(ENOMOTO_MIP_CAPAGG="f"), cap1f=dict(ENOMOTO_MIP_CAPAGG="1f"), capa=dict(ENOMOTO_MIP_CAPAGG="a"), capaf=dict(ENOMOTO_MIP_CAPAGG="af"), capam=dict(ENOMOTO_MIP_CAPAGG="am"), capafm=dict(ENOMOTO_MIP_CAPAGG="afm"), g=dict(ENOMOTO_MIP_FORMUP="g"), g2=dict(ENOMOTO_MIP_FORMUP="g2"))
sets = json.load(open(D / "sets.json")); P = [q for p in sys.argv[5:] for q in (sets[p[1:]] if p[0] == "@" else [p])]; lock = threading.Lock()
done = {(r["p"], r["arm"], r["tl"], r["ver"]) for r in map(json.loads, open(F))} if F.exists() else set()
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_CAPAGG_LOG="1", ENOMOTO_MIP_FORMSTAGE="x", ENOMOTO_T_MIP_SEED="1")
def f(t):
    p, a = t; t0 = time.time()
    try: o = subprocess.run(["python3.13", str(R / "analysis/rel240g_20261228/worker.py"), "ours", f"{W}/mps/{p}.mps.gz", TL, "1", "1e-4"], env=env0 | ARM[a], capture_output=True, text=True, errors="replace", timeout=float(TL) * 1.5 + 40, cwd="/"); r = next((json.loads(l) for l in reversed(o.stdout.splitlines()) if l.startswith("{")), dict(status="crash", err=o.stderr[-300:])); L = o.stderr.splitlines()
    except subprocess.TimeoutExpired: r = dict(status="killed"); L = []
    c = [l for l in L if l.startswith("CAPAGG:")]; num = lambda l, k: float(l.split(f" {k} ")[1].split()[0])
    q = dict(p=p, arm=a, tl=TL, ver=V, st=r.get("status"), obj=r.get("objective"), bound=r.get("bound"), sec=r.get("time"), wall=round(time.time() - t0, 1), cuts=sum(num(l, "cuts") for l in c), calls=len(c), ticks=sum(num(l, "ticks") for l in c), root=num(c[0], "root") if c else None, warn=sum("cuts off the incumbent" in l for l in L), log=[l[:400] for l in L if "FORMSTAGE stage" in l or "FORMUP" in l or "inside the bounds" in l][:12], err=r.get("err"))
    with lock: open(F, "a").write(json.dumps(q, ensure_ascii=False) + "\n")
    return p, a, q["st"], q["bound"], q["cuts"], q["wall"]
with ThreadPoolExecutor(J) as E:
    for r in E.map(f, [(p, a) for p in P for a in arms if (p, a, TL, V) not in done and os.path.exists(f"{W}/mps/{p}.mps.gz")]): print(*r, flush=True)
