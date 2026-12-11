"""tgs と tgs+e (cmp8、種 1〜3) の集計: python summ_cmp8.py → 標準出力。問題 × スレッドごとに種 3 つの (状態, 目的値, 秒) を並べ、
設定ごとの PI の平均・証明・解ありの数を出す。PI は summ_cmp2.py と同じ定義。"""
import json, math
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
SOLU = json.loads((WT / "analysis/combo2_20261125/s2/solu.json").read_text())
SOLU.update({k: v for k, v in json.loads((WT / "analysis/bighighs_20261201/c/pw/solu.json").read_text()).items() if k not in SOLU})

def pgap(z, ref):
    if z is None or ref is None:
        return 1.0
    if abs(z - ref) <= 1e-9 * max(1.0, abs(ref)):
        return 0.0
    if z * ref < 0:
        return 1.0
    return min(1.0, abs(z - ref) / max(abs(z), abs(ref)))


def pi(res, ref, tl=60.0):
    acc, tp, gp = 0.0, 0.0, 1.0
    for t, z in res.get("trace") or []:
        t = min(t, tl); acc += gp * (t - tp); tp, gp = t, pgap(z, ref)
    return (acc + gp * (tl - tp)) / tl



R = {}
for l in open(D / "res_cmp8.jsonl"):
    r = json.loads(l); R[(r["problem"], r["threads"], r["conf"], r["seed"])] = r["result"]
CONFS = ["tgs", "tgse"]
probs = list(dict.fromkeys(k[0] for k in R))
agg = {c: [0, 0.0, 0, 0] for c in CONFS}
print("| 問題 | T | " + " | ".join(f"{c} (種 1・2・3: 状態 目的値 秒)" for c in CONFS) + " |")
print("|---|---:|" + "---|" * len(CONFS))
for p in probs:
    ref = SOLU.get(p, {}).get("value")
    for th in (1, 4):
        cells = []
        for c in CONFS:
            parts = []
            for s in (1, 2, 3):
                x = R.get((p, th, c, s))
                if not x:
                    parts.append("-"); continue
                st = {"optimal": "opt", "time_limit": "TL"}.get(x.get("status"), x.get("status"))
                z = x.get("objective")
                agg[c][0] += 1; agg[c][1] += pi(x, ref); agg[c][2] += st == "opt"; agg[c][3] += z is not None
                parts.append(f"{st} {'-' if z is None else f'{z:.6g}'} {x.get('time', 0):.0f}")
            cells.append(" / ".join(parts))
        print(f"| {p} | {th} | " + " | ".join(cells) + " |")
print()
print("| 設定 | 回 | PI の平均 | 最適の証明 | 解あり |")
print("|---|---:|---:|---:|---:|")
for c in CONFS:
    n, s, o, h = agg[c]
    print(f"| {c} | {n} | {s / max(n, 1):.4f} | {o} | {h} |")
