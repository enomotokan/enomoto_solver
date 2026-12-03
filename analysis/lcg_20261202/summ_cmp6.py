"""前後比べの集計: python summ_cmp.py → 標準出力。問題 × スレッドごとに、設定ごとの (状態, 目的値, 下界, ノード, 時間, primal integral) を並べる。
既知の値は analysis/combo2_20261125/s2/solu.json と P の solu.json。primal integral は analysis/cpsat_20261202/summ.py と同じ定義 (60 秒)。"""
import json, math
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
SOLU = json.loads((WT / "analysis/combo2_20261125/s2/solu.json").read_text())
SOLU.update({k: v for k, v in json.loads((WT / "analysis/bighighs_20261201/c/pw/solu.json").read_text()).items() if k not in SOLU})
R = {}
for f in ("res_cmp3.jsonl", "res_cmp5.jsonl", "res_cmp6.jsonl"):
    for l in open(D / f):
        r = json.loads(l); R[(r["problem"], r["threads"], r["conf"])] = r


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


CONFS = ["base", "tg3", "tgc", "tge", "tgce"]
probs = sorted({k[0] for k in R}, key=lambda p: list(R).index(next(k for k in R if k[0] == p)))
print("| 問題 | T | " + " | ".join(f"{c}: 状態 目的値 / 下界 / ノード / 秒 / PI" for c in CONFS) + " |")
print("|---|---:|" + "---|" * len(CONFS))
agg = {c: [0, 0.0, 0, 0] for c in CONFS}
for p in probs:
    ref = SOLU.get(p, {}).get("value")
    for th in (1, 4):
        cells = []
        for c in CONFS:
            r = R.get((p, th, c))
            if not r:
                cells.append("-"); continue
            x = r["result"]
            st = {"optimal": "opt", "time_limit": "TL"}.get(x.get("status"), x.get("status"))
            z = x.get("objective"); b = x.get("bound")
            v = pi(x, ref)
            agg[c][0] += 1; agg[c][1] += v; agg[c][2] += st == "opt"; agg[c][3] += 0 if z is None else 1
            fz = "-" if z is None else f"{z:.6g}"
            fb = "-" if b is None or (isinstance(b, float) and not math.isfinite(b)) else f"{b:.6g}"
            cells.append(f"{st} {fz} / {fb} / {x.get('nodes')} / {x.get('time', 0):.1f} / {v:.3f}")
        print(f"| {p} | {th} | " + " | ".join(cells) + " |")
print()
print("| 設定 | 回 | PI の平均 | 最適の証明 | 解あり |")
print("|---|---:|---:|---:|---:|")
for c in CONFS:
    n, s, o, h = agg[c]
    print(f"| {c} | {n} | {s / max(n, 1):.4f} | {o} | {h} |")
