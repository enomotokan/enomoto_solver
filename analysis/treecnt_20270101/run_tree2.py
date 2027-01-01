"""小さな木の続き (README 1.8 節): python3 run_tree2.py <seeds|deep|why|par|rnd|obj|proj|rwhy|rfix>。4 本並べ、続きから回る。出力 gub_tree_<段>.jsonl"""
import json, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from common import D, mark
step = sys.argv[1]; S = "/home/user/treecnt_dump"; OUT = D / f"gub_tree_{step}.jsonl"; mark("A tree " + step); T = []
BAD = ["graphdraw-domain", "neos-5107597-kakapo", "lotsize", "supportcase26"]
GOOD = ["n3div36", "leo1", "blp-ic98", "50v-10", "supportcase42", "neos-3024952-loue", "nexp-150-20-8-5", "gen-ip054", "mas76", "mas74", "neos5"]
if step == "seeds": T = [(p, s, 120, {}) for s in (2, 3) for p in GOOD[:7] + BAD + ["roll3000", "neos-1456979", "milo-v12-6-r2-40-1", "uct-subprob", "map10", "neos-3216931-puriri", "neos-5195221-niemur"] + GOOD[7:] + ["eil33-2", "mik-250-20-75-4", "timtab1", "gen-ip002", "qiu"]]
if step == "why": T = [(p, s, 90, {"TN_ARMS": a}) for s in (1, 2) for p in BAD + GOOD for a in ("MIX,MIX:min,MIX:phi,MIX:pt,MIX:mt,MIX:lt",) + (("MIX:80,MIX:c20,MIX:-D,MIX:-和,MIX:-クリーク,MIX:-R",) if p in BAD or p in ("50v-10", "leo1", "gen-ip054", "mas74") else ())]
if step == "deep": T = [(p, 1, w, {"TN_ARMS": a, "TN_NODES": "2000", "TN_HEAVY": "100"}) for p, w in (("supportcase42", 1500), ("n3div36", 1500), ("neos5", 900), ("mas74", 900), ("mas76", 900), ("gen-ip054", 900)) for a in ("MIX", "C", "MIX:d0", "MIX:d3", "MIX:d6", "MIX:d10")]
if step == "par": # 平行の数え (1.12 節)。1 問 6 MB になることがあるので、生の記録は git の外に置く
    from probs import ALL
    OUT = __import__("pathlib").Path(S) / "gub_par.jsonl"; T = [(p, 1, 150, {"TN_ARMS": "MIX", "TN_NODES": "100", "TN_PAR": "1"}) for p in ALL if os.path.exists(f"{S}/{p}_t0_info.json")]
if step == "rnd": # 丸めた式を足した木 (1.10 節の線に届いたので)。1.1 倍以上の節が 2 割以上ある 13 問と、数えで必ず含めた問題・節の多い問題
    T = [(p, s, 120, {"TN_ARMS": "MIX,MIX:r"}) for s in (1, 2, 3) for p in ["50v-10", "graphdraw-domain", "n3div36", "milo-v12-6-r2-40-1", "nexp-150-20-8-5", "neos-5195221-niemur", "neos-3024952-loue", "gen-ip002", "mas74", "timtab1", "mik-250-20-75-4", "lotsize", "neos-1456979", "leo1", "blp-ic98", "roll3000", "gen-ip054", "mas76", "pk1", "neos5"]]
if step == "proj": # 道の式・候補どうし・目的との平行を、生の係数とアフィン包への射影で (1.12・1.13 節を 1 回で)
    from probs import ALL
    OUT = __import__("pathlib").Path(S) / "gub_proj.jsonl"; T = [(p, 1, 250, {"TN_ARMS": "MIX", "TN_NODES": "100", "TN_OBJ": "6", "TN_PAR": "1"}) for p in ALL if os.path.exists(f"{S}/{p}_t0_info.json")]
if step == "obj": # 目的と平行な式 (1.13 節)
    from probs import ALL
    OUT = __import__("pathlib").Path(S) / "gub_obj.jsonl"; T = [(p, 1, 200, {"TN_ARMS": "MIX", "TN_NODES": "100", "TN_OBJ": "6"}) for p in ALL if os.path.exists(f"{S}/{p}_t0_info.json")]
RP = ["mas74", "mik-250-20-75-4", "gen-ip054", "gen-ip002", "mas76", "timtab1", "50v-10", "neos-3024952-loue", "nexp-150-20-8-5", "leo1", "neos-5195221-niemur", "roll3000"]
if step == "rwhy": T = [(p, 1, 200, {"TN_ARMS": "MIX:r", "TN_NODES": "60", "TN_WHY": "12"}) for p in RP] # 丸めが損をする訳 (1.15 節)
if step == "rfix": T = [(p, s, 150, {"TN_ARMS": a}) for s in (1, 2) for p in RP for a in ("MIX,MIX:r,MIX:r:h", "MIX:L,MIX:r:L,MIX:r:P")]
EP = ["50v-10", "blp-ic98", "leo1", "n3div36", "milo-v12-6-r2-40-1", "uct-subprob", "lotsize", "neos-3024952-loue", "map10", "nexp-150-20-8-5", "neos-5107597-kakapo", "gen-ip054", "gen-ip002", "mas74", "mas76", "neos5", "pk1", "timtab1", "mik-250-20-75-4", "neos-1456979", "qiu", "roll3000", "supportcase26", "eil33-2"]
if step == "ecut": T = [(p, s, 120, {"TN_ARMS": "C:oc,C:oc:e,MIX:oc,MIX:o,MIX:o:e,MIX:o:e3"}) for s in map(int, sys.argv[2:] or "12") for p in EP] # 双対から作るカットを木で (1.20 節)
done = {(r["problem"], r["seed"], r.get("arm")) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
def one(t):
    p, s, w, e = t; a = [x for x in e.get("TN_ARMS", "C,CR,MIX").split(",") if (p, s, x) not in done]
    if not a: return
    try: r = subprocess.run([sys.executable, str(D / "gub.py"), p, f"{S}/{p}_t0", str(OUT), "tree", str(s), str(w)], capture_output=True, text=True, timeout=w * (len(a) + 2) + 600, env=os.environ | e | {"TN_ARMS": ",".join(a), "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"}); m = r.stderr[-300:]
    except subprocess.TimeoutExpired: m = "時間切れ"
    print(p, s, a, m or "ok", flush=True)
with ThreadPoolExecutor(4) as ex: list(ex.map(one, T))
