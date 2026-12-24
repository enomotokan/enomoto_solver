"""机上の見積もり: 根の最初の k 周の手がかりだけで「続ける / やめる (= 既定と同じになると見なす)」を決めたら、得と害のどれだけが残るか。
固定値は使わず、印つき (増やした変数上下限を使ったカット) と印なしの大小だけで決める。最後の 2 つは両方の腕を k 周ずつ試す形 (手間は k 周ぶん二重)。
python3 rule.py [res.jsonl]"""
from sum import *
div = lambda a, b: a / b if b else None
def row(r, a, k):
    v = [x for x in r[a]["vbn"] if x[0] == 0]; return v[min(k, len(v)) - 1] if v else None
def ge(a, b): return True if a is None else (b is None or a >= b)
def two(r, k, per):
    v, d, lp = row(r, "vb", k), row(r, "def", k), r["vb"]["root_lp_value"]
    if not v or not d: return True
    f = lambda x: (x[1] - lp) / (x[10] if per and x[10] else 1)
    return f(v) >= f(d) * (1 - 1e-12) if f(d) >= 0 else f(v) >= f(d)
one = lambda f: lambda r, k: (lambda x: True if not x or not x[3] else f(x))(row(r, "vb", k))
RULES = {"採用率 (選んだ÷候補)": one(lambda x: ge(div(x[5], x[3]), div(x[4], x[2]))), "効いた率 (張りつき÷候補)": one(lambda x: ge(div(x[7], x[3]), div(x[6], x[2]))),
         "伸び÷候補": one(lambda x: ge(div(x[9], x[3]), div(x[8], x[2]))), "伸び÷選んだ本数": one(lambda x: ge(div(x[9], x[5]), div(x[8], x[4]))),
         "伸びの過半が印つき": one(lambda x: x[9] >= x[8]),
         "両方を試す: 界": lambda r, k: two(r, k, 0), "両方を試す: 界の伸び÷分離の手間": lambda r, k: two(r, k, 1)}
def desk(C, d):
    gain, harm = sum(max(d(r), 0) for r in C), -sum(min(d(r), 0) for r in C)
    print(f"問題 {len(C)}: 得の和 {gain:.2f}、害の和 {harm:.2f}")
    for n, f in RULES.items():
        for k in (1, 2, 5):
            K = [r for r in C if f(r, k)]; g, h = sum(max(d(r), 0) for r in K), -sum(min(d(r), 0) for r in K)
            print(f"  {n:20s} k={k}: 続ける {len(K):3d}/{len(C)} 得 {g/gain:4.0%} 害 {h/harm:4.0%} 差し引き {g-h:+.2f}")
if __name__ == "__main__":
    C = [r for r in G if r["d"] is not None]
    desk(C, lambda r: r["d"]); print("neos-595904 を除く"); desk([r for r in C if r["problem"] != "neos-595904"], lambda r: r["d"])
