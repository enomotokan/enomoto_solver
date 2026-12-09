"""分担表 shards.json を作る: python analysis/nolcg_20261209/plan.py <build> <分担の数>
- 仕事: P58 の 1T・4T、種 1・2、60 秒、腕 def・nolcg。P58 4T 種 1 に腕 nolin・nothr を足す。lcgproof 19 問 (analysis/lcgproof_20261207/picked.json) の 4T、種 1・2、300 秒、腕 def・nolcg。
- 同じ問題の仕事は全部 1 つの分担にまとめる (同じ (問題, 種) の腕を同じ台で回すため)。見積りは prelcgdef の D の時間 (上限で頭打ち) + 3 秒、なければ上限。重い順に軽い分担へ (LPT)。"""
import json, sys
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent
sys.path.insert(0, str(D.parent / "cbcimpl_20261029"))
import probs as _p58  # noqa: E402
LCGP = [r["problem"] for r in json.loads((D.parent / "lcgproof_20261207/picked.json").read_text())["picked"]]
build, n = sys.argv[1], int(sys.argv[2])

est = {}
PD = D.parent / "prelcgdef_20261209"
for f in ["res_p58_1t_a.jsonl", "res_p58_1t_b.jsonl", "res_p58_4t.jsonl", "res_lcg_4t_a.jsonl", "res_lcg_4t_b.jsonl"]:
    for l in (PD / f).read_text().splitlines():
        r = json.loads(l)
        if not r["cfg"].startswith("D_"): continue
        t = r["result"].get("time") if r["result"].get("status") == "optimal" else r["tl"]
        est[(r["problem"], int(r["threads"]), r["tl"], r["seed"])] = min(t or r["tl"], r["tl"]) + 3


def cost(j):
    return sum(est.get((j["problem"], j["th"], j["tl"], s), j["tl"] + 3) for s in j["seeds"]) * len(j["arms"])


groups = defaultdict(list)
for p in _p58.PROBS:
    for th in (1, 4):
        groups[p].append({"problem": p, "set": "p58", "th": th, "tl": 60, "seeds": [1, 2], "arms": ["def", "nolcg"]})
    groups[p].append({"problem": p, "set": "p58x", "th": 4, "tl": 60, "seeds": [1], "arms": ["def", "nolin", "nothr"]})
for p in LCGP:
    groups[p].append({"problem": p, "set": "lcgproof", "th": 4, "tl": 300, "seeds": [1, 2], "arms": ["def", "nolcg"]})
# p58x の def は p58 の def (4T 種 1) と同じ回なので、run.py が同じ cfg を飛ばす (同じ分担・同じ結果ファイル)
gc = {p: sum(cost(j) for j in js) - sum(est.get((p, 4, 60, 1), 63) for j in js if j["set"] == "p58x") for p, js in groups.items()}
sh = [[] for _ in range(n)]; load = [0.0] * n
for p in sorted(gc, key=lambda p: -gc[p]):
    k = min(range(n), key=lambda i: load[i]); sh[k] += groups[p]; load[k] += gc[p]
(D / "shards.json").write_text(json.dumps({"build": build, "shards": sh}, indent=1) + "\n")
runs = sum(len(j["seeds"]) * len(j["arms"]) for s in sh for j in s) - sum(1 for s in sh for j in s if j["set"] == "p58x")
print(f"仕事 {sum(len(s) for s in sh)}、求解 {runs} 回、見積りの合計 {sum(load)/3600:.1f} 時間")
for k in range(n): print(k, f"{load[k]/3600:.2f} 時間", len({j['problem'] for j in sh[k]}), "問")
