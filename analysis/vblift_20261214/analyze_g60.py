"""門つき VBLIFT の 101 問の比べ (res_g60_s0〜s7.jsonl、def・vblg × 1T・4T × 種 1・2、60 秒) の集計:
python analysis/vblift_20261214/analyze_g60.py
門が開いた (まとめた行がある) 問題を、結果の alns の「VBLIFT g」の行から拾い、開いた問題と開かない問題に分けて数える。"""
import glob, json, math, re
from pathlib import Path
D = Path(__file__).resolve().parent
R = {}
opened = {}
for f in sorted(glob.glob(str(D / "res_g60_s*.jsonl"))):
    sh = int(re.search(r"_s(\d+)", f).group(1))
    for l in open(f):
        r = json.loads(l)
        R[(r["problem"], r["cfg"], r["seed"])] = (r["result"], sh)
for l in open(D / "trigger.txt"):
    m = re.search(r"^(\S+) .*merged variable lower bound rows into (\d+) rows", l)
    if m and int(m.group(2)) > 0:
        opened[m.group(1)] = int(m.group(2))
probs = sorted({p for p, _, _ in R})
print(f"{len(probs)} 問、{len(R)} 行、crash {sum(1 for v, _ in R.values() if str(v.get('status')).startswith('crash'))}")
print(f"門が開いた問題 (まとめた行の数、どこかの回の前処理で): {opened}")
solved = lambda v: v.get("status") in ("optimal", "infeasible")
for th in ("t1", "t4"):
    for grp, sel in (("全部", lambda p: True), ("門が開いた", lambda p: p in opened), ("門が開かない", lambda p: p not in opened)):
        pairs = [(R[(p, f"def_{th}", s)][0], R[(p, f"vblg_{th}", s)][0]) for p in probs if sel(p) for s in (1, 2) if (p, f"def_{th}", s) in R and (p, f"vblg_{th}", s) in R]
        if not pairs:
            continue
        sa = sum(solved(a) for a, _ in pairs); sb = sum(solved(b) for _, b in pairs)
        bs = [(float(a["time"]), float(b["time"])) for a, b in pairs if solved(a) and solved(b)]
        g = math.exp(sum(math.log((tb + 1) / (ta + 1)) for ta, tb in bs) / max(1, len(bs)))
        w = l_ = t = 0
        for a, b in pairs:
            if a.get("status") == "time_limit" and b.get("status") == "time_limit":
                oa, ob = a.get("objective"), b.get("objective")
                if oa is None and ob is None:
                    t += 1
                elif oa is None or (ob is not None and ob < oa - 1e-6 * max(1, abs(oa))):
                    w += 1
                elif ob is None or (oa is not None and oa < ob - 1e-6 * max(1, abs(oa))):
                    l_ += 1
                else:
                    t += 1
        print(f"  {th} {grp}: 組 {len(pairs)}、解けた def {sa} / vblg {sb}、両方解けた {len(bs)} 組の時間比 (vblg/def、1 秒ずらしの幾何平均) {g:.3f}、両方時間切れの暫定解 vblg の勝ち {w}・負け {l_}・分け {t}")
    # 最適値の食い違い
bad = []
for p in probs:
    v = [R[k][0].get("objective") for k in R if k[0] == p and R[k][0].get("status") == "optimal"]
    v = [x for x in v if isinstance(x, (int, float))]
    if v and max(v) - min(v) > 1e-6 * max(1, abs(v[0])):
        bad.append(p)
print("最適値の食い違い:", bad or "なし")
for p in sorted(opened):
    print(" ", p, {f"{c}_{th} s{s}": (R[(p, f'{c}_{th}', s)][0].get('status', '?')[:4], round(float(R[(p, f'{c}_{th}', s)][0].get('time') or 0)), R[(p, f'{c}_{th}', s)][0].get('objective')) for th in ('t1', 't4') for c in ('def', 'vblg') for s in (1, 2) if (p, f'{c}_{th}', s) in R})
