"""分担表 shards.json を作る: python analysis/clqtab_20261220/plan.py <build> <分担の数>
(analysis/nodelpts_20261211/plan.py の型)
- 仕事 (3): 取りこぼしていた対が入る問題・作る時間の目立つ問題 (analysis/cliquetable_20261220 §3・§4) の 1T・4T・種 1・600 秒 (set は clq)。
- 仕事 (4): P58 (analysis/cbcimpl_20261029/probs.py) の 1T・4T・種 1・600 秒 (HEAD5 の指示)。腕は def (既定) と tab (ENOMOTO_MIP_CLQTAB=1)。
- 同じ問題の仕事は全部 1 つの分担にまとめる。見積りは lpstrong_20261218 の res240_all の def_t1 と alnsarm_recheck_20261219 の def_t1・def_t4 の時間
  (4T がなければ 1T の半分、上限で頭打ち) + 3 秒、なければ上限 + 3 秒。重い順に軽い分担へ (LPT)。"""
import json, sys
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent
sys.path.insert(0, str(D.parent / "cbcimpl_20261029"))
import probs as _p58  # noqa: E402
CLQ = ["s100", "proteindesign121hz512p9", "proteindesign122trx11p8", "proteindesign121pgb11p9", "neos-4533806-waima", "neos-4555749-wards",
       "neos-4531126-vouga", "satellites2-25", "satellites3-25", "satellites4-25", "s250r10", "co-100",
       "nw04", "square41", "square47", "eilA101-2", "supportcase6", "ds", "nursesched-medium-hint03", "nursesched-medium04", "gmut-76-50", "gmut-75-50"]
build, n = sys.argv[1], int(sys.argv[2])
ARMS = ["def", "tab"]
est = {}
srcs = [(D.parent / "lpstrong_20261218" / "res240_all.jsonl", {"def_t1": 1}),
        (D.parent / "alnsarm_recheck_20261219" / "res_t1.jsonl", {"def_t1": 1}), (D.parent / "alnsarm_recheck_20261219" / "res_t4.jsonl", {"def_t4": 4})]
for f, cfgs in srcs:
    for l in open(f):
        r = json.loads(l)
        if r.get("cfg") in cfgs:
            res = r["result"]
            est[(r["problem"], cfgs[r["cfg"]])] = res.get("time") if res.get("status") in ("optimal", "infeasible") else r["tl"]


def cost(j):
    e = est.get((j["problem"], j["th"]))
    if e is None and j["th"] == 4 and (j["problem"], 1) in est:
        e = est[(j["problem"], 1)] / 2
    e = j["tl"] if e is None else min(e, j["tl"])
    return (e + 3) * len(j["seeds"]) * len(j["arms"])


groups = defaultdict(list)
for th in (1, 4):
    for p in CLQ:
        groups[p].append({"problem": p, "set": "clq", "th": th, "tl": 600, "seeds": [1], "arms": ARMS})
    for p in _p58.PROBS:
        groups[p].append({"problem": p, "set": "p58", "th": th, "tl": 600, "seeds": [1], "arms": ARMS})
gc = {p: sum(cost(j) for j in js) for p, js in groups.items()}
sh = [[] for _ in range(n)]; load = [0.0] * n
for p in sorted(gc, key=lambda p: -gc[p]):
    k = min(range(n), key=lambda i: load[i]); sh[k] += groups[p]; load[k] += gc[p]
(D / "shards.json").write_text(json.dumps({"build": build, "shards": sh}, indent=1) + "\n")
runs = sum(len(j["seeds"]) * len(j["arms"]) for s in sh for j in s)
print(f"仕事 {sum(len(s) for s in sh)}、求解 {runs} 回、見積りの合計 {sum(load)/3600:.1f} 時間")
for k in range(n): print(k, f"{load[k]/3600:.2f} 時間", len({j['problem'] for j in sh[k]}), "問")
