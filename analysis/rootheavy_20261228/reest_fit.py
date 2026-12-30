"""収束の途中から残りの反復を当てる式の比べ: python3 reest_fit.py <reest_trace.py の出力>
w = 許容に対する残差の倍率の最大 (ここまでの最小)。全 = 始めからの傾き、半 = 後ろ半分の傾き、大 = 2 つの長い方。値は log2(見込みの合計 ÷ 実際の合計)"""
import json, math, sys
import numpy as np
D = []
for r in map(json.loads, open(sys.argv[1])):
    if not r["rel"] or not r["end"] or "NotSolved" in r["end"]: continue
    # 同じ反復の数に戻ったら別の内点法。最後のものを使う
    L = []
    for v in r["rel"]:
        if L and v[0] <= L[-1][0]: L = []
        L.append(v)
    w = np.minimum.accumulate([max(max(v[1:]), 1e-300) for v in L]); D.append((r["p"], w, len(w)))
def pred(w, k, h):
    lw = math.log(max(w[k], 1.0)); f = lambda a: math.inf if w[a] <= w[k] else (k - a) * lw / math.log(w[a] / w[k])
    if lw == 0: return k + 1
    A, B = f(0), f(k // 2); return k + {"全": A, "半": B, "大": max(A, B), "小": min(A, B)}[h]
print("使える問題", len(D), "反復の数の分位", np.quantile([n for *_, n in D], [.1, .25, .5, .75, .9]))
for k in (6, 8, 12, 16, 24, 32, 48, 64):
    Q = [(w, n) for _, w, n in D if n > k + 2]
    if len(Q) < 5: continue
    row = [f"反復 {k} ({len(Q)} 問)", "48 固定 " + str(np.round(np.quantile([math.log2(48 / n) for _, n in Q], [.1, .5, .9]), 2))]
    for h in "全半大小": e = [min(9, math.log2(pred(w, k, h) / n)) for w, n in Q]; row.append(f"{h} {np.round(np.quantile(e, [.1, .5, .9]), 2)} 絶対平均 {np.mean(np.abs(e)):.2f}")
    print(" | ".join(row))
print("長い問題 (反復 90 以上) の見込みの合計:")
for p, w, n in D:
    if n >= 90: print(" ", p, n, {k: [round(min(pred(w, k, h), 9999)) for h in "全半"] for k in (8, 12, 16, 24, 32, 48, 64) if k < n}, "w", [f"{w[k]:.0e}" for k in (0, 8, 16, 32, 64) if k < n])
# 2 つ目の式: 下がる速さは残差そのもの (主・双対・ギャップごと)、残りの距離は今の許容に対する倍率。残りは 3 つの最大
R = []
for r in map(json.loads, open(sys.argv[1])):
    if not r.get("raw") or not r["end"] or "NotSolved" in r["end"]: continue
    s = max([0] + [i for i in range(1, len(r["rel"])) if r["rel"][i][0] <= r["rel"][i - 1][0]])
    rel = np.array([v[1:] for v in r["rel"][s:]]); raw = np.maximum(np.minimum.accumulate(np.array([v[1:] for v in r["raw"][s:]]), axis=0), 1e-300); R.append((r["p"], rel, raw, len(rel)))
def pred2(rel, raw, k, a):
    m = 0.0
    for i in range(3):
        d = math.log(max(rel[k][i], 1.0))
        if d > 0: q = math.log(raw[a][i] / raw[k][i]); m = max(m, d * (k - a) / q if q > 0 else math.inf)
    return k + max(m, 1)
if R:
    print("\n2 つ目の式", len(R), "問。値は |log2(見込み ÷ 実際)| (上限 9) の平均・中央と、当たり (2 倍以内) の割合")
    for k in (8, 12, 16, 24, 32, 48, 64):
        Q = [(a, b, n) for _, a, b, n in R if n > k + 2]
        if len(Q) < 5: continue
        o = [f"反復 {k} ({len(Q)} 問)"]
        for nm, f in (("48 固定", lambda a, b: max(48, k + 1)), ("2k", lambda a, b: 2 * k), ("max(48,2k)", lambda a, b: max(48, 2 * k)), ("残差・全", lambda a, b: pred2(a, b, k, 0)), ("残差・半", lambda a, b: pred2(a, b, k, k // 2)), ("残差・後ろ 5", lambda a, b: pred2(a, b, k, max(0, k - 5)))):
            e = [min(9, abs(math.log2(f(a, b) / n))) for a, b, n in Q]; g = [math.log2(min(f(a, b), 1e5) / n) for a, b, n in Q]; o.append(f"{nm} {np.mean(e):.2f}/{np.median(e):.2f} 2倍内 {np.mean(np.array(e) <= 1):.0%} 中央 {np.median(g):+.2f} 順位相関 {np.corrcoef(np.argsort(np.argsort(g + np.log2([q[2] for q in Q]))), np.argsort(np.argsort([q[2] for q in Q])))[0, 1]:+.2f}")
        print(" | ".join(o))
