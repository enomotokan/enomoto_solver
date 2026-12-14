"""分担表 shards.json を作る: python analysis/nodelpts_20261211/plan.py <build> <分担の数> <NODELPTS の値>
(analysis/stronglp1_20261211/plan.py の写し。STRONGLP1 と比べられるよう問題をそろえる)
- 仕事: cpsatab の 11 問 (analysis/cpsatab_20261202/README.md 2 節) の 1T・4T・種 1〜3・600 秒 (set は cpsat)、
  P58 (analysis/cbcimpl_20261029/probs.py) の 1T・4T・種 1〜3・60 秒。
  腕は def (既定) と nlt (ENOMOTO_MIP_NODELPTS=<値>)。
- 同じ問題の仕事は全部 1 つの分担にまとめる (同じ (問題, 種) の腕を同じ台で回すため)。
- 見積りは nolcg_20261209 の def の時間 (1T は 4T の 2 倍とみる) (上限で頭打ち、種で平均) + 3 秒、なければ上限 + 3 秒。重い順に軽い分担へ (LPT)。"""
import json, sys
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent
sys.path.insert(0, str(D.parent / "cbcimpl_20261029"))
import probs as _p58  # noqa: E402
CPSAT = ["comp07-2idx", "comp21-2idx", "splice1k1", "supportcase6", "neos-662469", "nursesched-medium-hint03", "square47",
         "highschool1-aigio", "mzzv11", "30n20b8", "proteindesign122trx11p8"]
build, n, val = sys.argv[1], int(sys.argv[2]), sys.argv[3]
ARMS = ["def", "nlt"]

acc = defaultdict(list)
for f in sorted((D.parent / "nolcg_20261209").glob("res_s*.jsonl")):
    for l in f.read_text().splitlines():
        if not l.strip(): continue
        r = json.loads(l)
        if r["arm"] != "def": continue
        t = r["result"].get("time") if r["result"].get("status") in ("optimal", "infeasible") else r["tl"]
        acc[(r["problem"], int(r["threads"]), r["tl"])].append(min(t or r["tl"], r["tl"]))
est = {k: sum(v) / len(v) + 3 for k, v in acc.items()}


def cost(j):
    e = est.get((j["problem"], j["th"], j["tl"]))
    if e is None and j["th"] == 1 and (j["problem"], 4, j["tl"]) in est:
        e = min(2 * est[(j["problem"], 4, j["tl"])], j["tl"] + 3)
    return (e if e is not None else j["tl"] + 3) * len(j["seeds"]) * len(j["arms"])


groups = defaultdict(list)
for th in (1, 4):
    for p in CPSAT:
        groups[p].append({"problem": p, "set": "cpsat", "th": th, "tl": 600, "seeds": [1, 2, 3], "arms": ARMS})
    for p in _p58.PROBS:
        groups[p].append({"problem": p, "set": "p58", "th": th, "tl": 60, "seeds": [1, 2, 3], "arms": ARMS})
gc = {p: sum(cost(j) for j in js) for p, js in groups.items()}
sh = [[] for _ in range(n)]; load = [0.0] * n
for p in sorted(gc, key=lambda p: -gc[p]):
    k = min(range(n), key=lambda i: load[i]); sh[k] += groups[p]; load[k] += gc[p]
(D / "shards.json").write_text(json.dumps({"build": build, "nodelpts": val, "shards": sh}, indent=1) + "\n")
runs = sum(len(j["seeds"]) * len(j["arms"]) for s in sh for j in s)
print(f"仕事 {sum(len(s) for s in sh)}、求解 {runs} 回、見積りの合計 {sum(load)/3600:.1f} 時間")
for k in range(n): print(k, f"{load[k]/3600:.2f} 時間", len({j['problem'] for j in sh[k]}), "問")
