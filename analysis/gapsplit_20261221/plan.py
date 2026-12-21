"""対象の問題と分担を作る: python3 plan.py N → problems.json・shards.json (N 分担、見積り時間で貪欲に分ける)。
対象 (README 1 節): benchmark 240 問で HiGHS 1T (rel240d) が今に近い既定 1T (rel240e) より速いか HiGHS だけ解けた 62 問、
両方解けないが HiGHS のギャップが当方の半分未満の 22 問、P58 のうち 240 問に入らない 16 問 (HiGHS の結果がないので測る)。"""
import json, glob, math, sys
from pathlib import Path
D = Path(__file__).parent; A = D.parent
sys.path.insert(0, str(A / "cbcimpl_20261029")); import probs  # noqa: E402
N = int(sys.argv[1]) if len(sys.argv) > 1 else 1
def load(d, cfg):
    o = {}
    for f in glob.glob(str(A / d / "res*.jsonl")):
        for l in open(f):
            try: r = json.loads(l)
            except Exception: continue
            if r.get("cfg") == cfg and r.get("tl") == 600: o[r["problem"]] = r["result"]
    return o
H = load("rel240d_20261209", "highs_t1"); E = load("rel240e_20261218", "def_t1")
R = json.load(open(D / "cand_b240.json"))
def gap(x):
    o, b = x.get("objective"), x.get("bound")
    if o is None or b is None or not math.isfinite(o) or not math.isfinite(b): return None
    return abs(o - b) / max(abs(o), abs(b), 1e-9)
items = []
for r in R:
    p = r["problem"]
    if r["cls"] in ("highs_faster", "highs_only"):
        items.append({"problem": p, "group": r["cls"], "est": r["ours"][1] + r["highs"][1] + 20})
    elif r["cls"] == "both_unsolved":
        gh, ge = gap(H[p]), gap(E[p])
        if gh is not None and (ge is None or gh < 0.5 * ge):
            items.append({"problem": p, "group": "both_unsolved_highs_closer", "est": 1220})
B = {r["problem"] for r in R}
for p in probs.PROBS:
    if p not in B: items.append({"problem": p, "group": "p58_only", "est": 120})
json.dump(items, open(D / "problems.json", "w"), indent=0)
sh = [[] for _ in range(N)]; load_ = [0.0] * N
for it in sorted(items, key=lambda x: -x["est"]):
    k = min(range(N), key=lambda i: load_[i]); sh[k].append(it["problem"]); load_[k] += it["est"]
json.dump(sh, open(D / "shards.json", "w"), indent=0)
print(len(items), {g: sum(1 for i in items if i["group"] == g) for g in sorted({i["group"] for i in items})}, "est h per shard", [round(x / 3600, 1) for x in load_])
