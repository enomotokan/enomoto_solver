"""小さな木の続き (README 1.8 節): python3 run_tree2.py <seeds|deep|why>。4 本並べ、続きから回る。出力 gub_tree_<段>.jsonl"""
import json, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from common import D, mark
step = sys.argv[1]; S = "/home/user/treecnt_dump"; OUT = D / f"gub_tree_{step}.jsonl"; mark("A tree " + step); T = []
BAD = ["graphdraw-domain", "neos-5107597-kakapo", "lotsize", "supportcase26"]
GOOD = ["n3div36", "leo1", "blp-ic98", "50v-10", "supportcase42", "neos-3024952-loue", "nexp-150-20-8-5", "gen-ip054", "mas76", "mas74", "neos5"]
if step == "seeds": T = [(p, s, 120, {}) for s in (2, 3) for p in GOOD[:7] + BAD + ["roll3000", "neos-1456979", "milo-v12-6-r2-40-1", "uct-subprob", "map10", "neos-3216931-puriri", "neos-5195221-niemur"] + GOOD[7:] + ["eil33-2", "mik-250-20-75-4", "timtab1", "gen-ip002", "qiu"]]
if step == "why": T = [(p, s, 90, {"TN_ARMS": a}) for s in (1, 2) for p in BAD + GOOD for a in ("MIX,MIX:min,MIX:phi,MIX:pt,MIX:mt,MIX:lt",) + (("MIX:80,MIX:c20,MIX:-D,MIX:-和,MIX:-クリーク,MIX:-R",) if p in BAD or p in ("50v-10", "leo1", "gen-ip054", "mas74") else ())]
if step == "deep": T = [(p, 1, w, {"TN_ARMS": a, "TN_NODES": "2000", "TN_HEAVY": "100"}) for p, w in (("supportcase42", 1500), ("n3div36", 1500), ("neos5", 900), ("mas74", 900), ("mas76", 900), ("gen-ip054", 900)) for a in ("MIX", "C", "MIX:d0", "MIX:d3", "MIX:d6", "MIX:d10")]
done = {(r["problem"], r["seed"], r.get("arm")) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
def one(t):
    p, s, w, e = t; a = [x for x in e.get("TN_ARMS", "C,CR,MIX").split(",") if (p, s, x) not in done]
    if not a: return
    try: r = subprocess.run([sys.executable, str(D / "gub.py"), p, f"{S}/{p}_t0", str(OUT), "tree", str(s), str(w)], capture_output=True, text=True, timeout=w * (len(a) + 2) + 600, env=os.environ | e | {"TN_ARMS": ",".join(a), "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"}); m = r.stderr[-300:]
    except subprocess.TimeoutExpired: m = "時間切れ"
    print(p, s, a, m or "ok", flush=True)
with ThreadPoolExecutor(4) as ex: list(ex.map(one, T))
