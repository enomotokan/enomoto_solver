"""分担表 shards.json を作る: python analysis/rowfold_20261211/plan.py <build> <分担の数>
- primalset 56 問 (analysis/primalset_20261211/problems.json): 4T、種 1〜3、600 秒、腕 def・rf。
- 狙いの問題 (TARGETS): 1T、種 1〜3、600 秒、腕 def・rf。primalset に入っていないものは 4T も同じく回す。
  TARGETS = c240 (count.py の数え上げ) で G_row の動く列 > G の動く列 (ROWSYMH の 50 問) かつ行だけの eq 形で畳める 35 問
  と、畳めて解が出にくい問題 (EXTRA)。
- P58 (analysis/cbcimpl_20261029/probs.py): 1T・4T、種 1・2、60 秒、腕 def・rf (害の確かめ)。
- 同じ問題の仕事は全部 1 つの分担にまとめる (同じ (問題, 種) の腕を同じ台で回すため)。見積りは上限 + 3 秒 (P58 は prelcgdef の D の時間)。重い順に軽い分担へ (LPT)。"""
import json, sys
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent
sys.path.insert(0, str(D.parent / "cbcimpl_20261029"))
import probs as _p58  # noqa: E402
build, n = sys.argv[1], int(sys.argv[2])

PRIMAL = json.loads((D.parent / "primalset_20261211/problems.json").read_text())
summ = json.loads((D / "c240_summ.json").read_text())
EXTRA = ["satellites2-40", "satellites2-60-fs", "square41", "square47", "physiciansched3-3", "nursesched-sprint02", "nursesched-medium-hint03"]
TARGETS = sorted({o["p"] for o in summ if o["eq"] and o["rs"] and o["rs"][1] > o["rs"][0]} | set(EXTRA))

est = {}
PD = D.parent / "prelcgdef_20261209"
for f in ["res_p58_1t_a.jsonl", "res_p58_1t_b.jsonl", "res_p58_4t.jsonl"]:
    for l in (PD / f).read_text().splitlines():
        r = json.loads(l)
        if not r["cfg"].startswith("D_"): continue
        t = r["result"].get("time") if r["result"].get("status") == "optimal" else r["tl"]
        est[(r["problem"], int(r["threads"]), r["tl"], r["seed"])] = min(t or r["tl"], r["tl"]) + 3


def cost(j):
    return sum(est.get((j["problem"], j["th"], j["tl"], s), j["tl"] + 3) for s in j["seeds"]) * len(j["arms"])


groups = defaultdict(list)
for p in PRIMAL:
    groups[p].append({"problem": p, "set": "primal", "th": 4, "tl": 600, "seeds": [1, 2, 3], "arms": ["def", "rf"]})
for p in TARGETS:
    groups[p].append({"problem": p, "set": "target", "th": 1, "tl": 600, "seeds": [1, 2, 3], "arms": ["def", "rf"]})
    if p not in PRIMAL:
        groups[p].append({"problem": p, "set": "target", "th": 4, "tl": 600, "seeds": [1, 2, 3], "arms": ["def", "rf"]})
for p in _p58.PROBS:
    for th in (1, 4):
        groups[p].append({"problem": p, "set": "p58", "th": th, "tl": 60, "seeds": [1, 2], "arms": ["def", "rf"]})
gc = {p: sum(cost(j) for j in js) for p, js in groups.items()}
sh = [[] for _ in range(n)]; load = [0.0] * n
for p in sorted(gc, key=lambda p: -gc[p]):
    k = min(range(n), key=lambda i: load[i]); sh[k] += groups[p]; load[k] += gc[p]
(D / "shards.json").write_text(json.dumps({"build": build, "targets": TARGETS, "shards": sh}, indent=1) + "\n")
runs = sum(len(j["seeds"]) * len(j["arms"]) for s in sh for j in s)
print(f"狙い {len(TARGETS)} 問 (primalset と重なり {len(set(TARGETS) & set(PRIMAL))})、仕事 {sum(len(s) for s in sh)}、求解 {runs} 回、見積りの合計 {sum(load)/3600:.1f} 時間")
for k in range(n): print(k, f"{load[k]/3600:.2f} 時間", len({j['problem'] for j in sh[k]}), "問")

# 段 A (ふるい、HEAD5 12-11): python plan.py <build> <分担の数> a → shards_a.json。狙いの問題 × 4T × 種 1 × {def, rf}、600 秒。
# 見積りは rel240c の def_t4 の時間 (なければ上限) + 3 秒。
if len(sys.argv) > 3 and sys.argv[3] == "a":
    import glob
    e4 = {}
    for f in glob.glob(str(D.parent / "rel240c_20261204/res_s*.jsonl")):
        for l in open(f):
            r = json.loads(l)
            if r["cfg"] == "def_t4" and r["seed"] == 1:
                e4[r["problem"]] = min(r["result"].get("time") or 600, 600) + 3
    ja = {p: {"problem": p, "set": "screen", "th": 4, "tl": 600, "seeds": [1], "arms": ["def", "rf"]} for p in TARGETS}
    sa = [[] for _ in range(n)]; la = [0.0] * n
    for p in sorted(TARGETS, key=lambda p: -e4.get(p, 603)):
        k = min(range(n), key=lambda i: la[i]); sa[k].append(ja[p]); la[k] += 2 * e4.get(p, 603)
    (D / "shards_a.json").write_text(json.dumps({"build": build, "targets": TARGETS, "shards": sa}, indent=1) + "\n")
    for k in range(n): print("段 A", k, f"{la[k]/3600:.2f} 時間", len(sa[k]), "問")
