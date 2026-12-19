"""NODELPTS=12 を種 1〜3 で回し直す分担表 shards_r2.json を作る (HEAD5 の依頼 2026-12-14): python analysis/nodelpts_20261211/plan_r2.py <build> <分担の数>
- 仕事は shards.json と同じ問題 (cpsatab 11 問 × 1T・4T × 600 秒、P58 × 1T・4T × 60 秒)、種 1〜3。
- 腕は P58 で def・nlt・fix (lp を割合 FIX で混ぜるだけ、Thompson sampling の効き目を切り分ける)、cpsatab で def・nlt (時間の都合で fix は P58 だけ)。
- 同じ問題の仕事は 1 つの分担にまとめる (同じ (問題, 種) の腕を同じ台で回すため)。
- 見積りは 3 節の計測 (res_s*.jsonl) の def の時間 (解けなければ上限) の種の平均 + 3 秒。重い順に軽い分担へ (LPT)。"""
import json, sys
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent
build, n = sys.argv[1], int(sys.argv[2])
FIX = 0.5  # Thompson sampling が P58 で lp を選んだ割合 (4 節で 50%) に合わせる
old = json.loads((D / "shards.json").read_text())
acc = defaultdict(list)
for f in sorted(D.glob("res_s*.jsonl")):
    for l in f.read_text().splitlines():
        if not l.strip(): continue
        r = json.loads(l)
        if r["arm"] != "def": continue
        x = r["result"]
        t = min(x.get("time") or r["tl"], r["tl"]) if x.get("status") in ("optimal", "infeasible") else r["tl"]
        acc[(r["problem"], r["threads"], r["tl"])].append(t)
est = {k: sum(v) / len(v) + 3 for k, v in acc.items()}
groups = defaultdict(list)
for sh in old["shards"]:
    for j in sh:
        arms = ["def", "nlt", "fix"] if j["set"] == "p58" else ["def", "nlt"]
        groups[j["problem"]].append(dict(j, seeds=[1, 2, 3], arms=arms))


def cost(j):
    return est.get((j["problem"], j["th"], j["tl"]), j["tl"] + 3) * len(j["seeds"]) * len(j["arms"])


shards = [[] for _ in range(n)]
load = [0.0] * n
for p, js in sorted(groups.items(), key=lambda kv: -sum(cost(j) for j in kv[1])):
    i = min(range(n), key=lambda k: load[k])
    shards[i] += js
    load[i] += sum(cost(j) for j in js)
json.dump({"build": build, "nodelpts": "12", "fix": FIX, "tag": "_r2",
           "note": "HEAD5 の依頼 (2026-12-14): NODELPTS=12 を種 1〜3 で def と比べる。P58 は fix (lp を割合 fix で混ぜるだけ) も",
           "est_hours": [round(x / 3600, 2) for x in load], "shards": shards}, open(D / "shards_r2.json", "w"), indent=1, ensure_ascii=False)
print("見積り (時間):", [round(x / 3600, 2) for x in load], "計", round(sum(load) / 3600, 1))
