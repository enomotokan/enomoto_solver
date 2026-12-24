"""hsruler (rel240f と rel240d の比べの物差し、HEAD5 の依頼 2026-12-24) の分担表を作る: python analysis/hsruler_20261224/plan.py
rel240d の HiGHS の腕 (highs_t1・highs_t4) が両方とも 10〜400 秒で解いた (HiGHS の状態 Optimal・Infeasible) 問題から、種 20261224 で 20 問を選ぶ
(新しい結果を見る前に決める)。前の値は rel240d の行 (取り直しの印がある行はそれを優先、ほかは後の行) を使い、prev.json に書く。"""
import glob, json, random
from pathlib import Path
D = Path(__file__).resolve().parent
R = D.parent / "rel240d_20261209"
best = {}
for f in sorted(glob.glob(str(R / "res_*.jsonl"))):
    if "res_try" in f: continue
    for l in open(f):
        if not l.strip(): continue
        r = json.loads(l)
        if not r["cfg"].startswith("highs_"): continue
        key = (r["problem"], r["cfg"])
        if key in best and best[key].get("retake") and not r.get("retake"): continue
        best[key] = r
def ok(r): return r and r["result"]["status"] in ("Optimal", "Infeasible") and 10 <= r["result"]["time"] <= 400
probs = sorted({p for p, _ in best})
elig = [p for p in probs if ok(best.get((p, "highs_t1"))) and ok(best.get((p, "highs_t4")))]
pick = sorted(random.Random(20261224).sample(elig, 20))
shards = [[[p, c, 1, 600] for p in pick for c in ("highs_t1", "highs_t4")]]
prev = {f"{p} {c}": {k: best[(p, c)][k] for k in ("result", "cpu", "at", "shard", "retake") if k in best[(p, c)]} for p in pick for c in ("highs_t1", "highs_t4")}
for v in prev.values(): v["result"] = {k: v["result"].get(k) for k in ("status", "objective", "time")}
(D / "shards.json").write_text(json.dumps({"shards": shards, "eligible": elig, "seed": 20261224}, ensure_ascii=False) + "\n")
(D / "prev.json").write_text(json.dumps(prev, ensure_ascii=False, indent=1) + "\n")
print(f"候補 {len(elig)} 問 (問題 {len(probs)})、選んだ 20 問: {pick}")
