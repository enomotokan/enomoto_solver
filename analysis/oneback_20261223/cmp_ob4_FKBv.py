"""4T: 1 件ずつ戻した比の積と、全部戻した比 (tonight4 n4t4) を同じ問題で並べる。比は (秒+10) の相乗平均の post/戻し。
python3 cmp_ob4_FKBv.py (ファイルは中で決め打ち)"""
import json, math, random, os
D = os.path.dirname(os.path.abspath(__file__))
def load(files, tagmap):
    R = {}
    for f in files:
        for l in open(os.path.join(D, f)):
            r = json.loads(l); a = tagmap.get(r["tag"])
            if a is None: continue
            x = r["result"]; R.setdefault(r["problem"], {}).setdefault(r["seed"], {})[a] = x["time"] if x["status"] == "optimal" else r["tl"]
    return R
ob4 = load(["res_ob4_FKBv.jsonl", "res_ob4_s3_GGeu.jsonl"], {"ob4_post": "post", "ob4p_pre": "p", "ob4h_pre": "h", "ob4w_pre": "w"})
b4 = load(["res_b4_FKBv.jsonl"], {"obb_post": "post", "obb_pre": "b"})
n4 = load(["../tonight4_20261223/" + f for f in ["res_t4_A_GU3W.jsonl", "res_t4_B_FKBv.jsonl", "res_t4_s3_FKBv.jsonl"]], {"n4t4_post": "post", "n4t4_pre": "n4"})
def lr(R, arm, p, seeds=None):
    v = [math.log(S["post"] + 10) - math.log(S[arm] + 10) for s, S in R.get(p, {}).items() if arm in S and "post" in S and (seeds is None or s in seeds)]
    return sum(v) / len(v) if v else None
def boot(v):
    random.seed(1); n = len(v); bs = sorted(math.exp(sum(random.choice(v) for _ in range(n)) / n) for _ in range(10000)); return bs[250], bs[9749]
P = sorted(ob4)
for name, seeds in [("種 1〜3", None), ("種 1・2", {1, 2})]:
    print(f"== {name} (31 問。b は種 1・2 だけで mas74 なし)")
    rows = {}
    for p in P:
        x = {a: lr(ob4, a, p, seeds) for a in "phw"}; x["b"] = lr(b4, "b", p, seeds); x["n4"] = lr(n4, "n4", p, seeds); rows[p] = x
    for a in ["p", "h", "w", "b", "n4"]:
        v = [rows[p][a] for p in P if rows[p][a] is not None]; lo, hi = boot(v)
        print(f"  {a:3s} {math.exp(sum(v)/len(v)):.3f} [{lo:.3f}, {hi:.3f}] (問題 {len(v)})")
    Q = [p for p in P if all(rows[p][a] is not None for a in ["p", "h", "w", "b", "n4"])]
    prod = [sum(rows[p][a] for a in "phwb") for p in Q]; n4v = [rows[p]["n4"] for p in Q]
    print(f"  5 つがそろう {len(Q)} 問: 積 p·h·w·b {math.exp(sum(prod)/len(Q)):.3f}、全部戻し n4 {math.exp(sum(n4v)/len(Q)):.3f}、差 (n4/積) {math.exp((sum(n4v)-sum(prod))/len(Q)):.3f} {boot([a-b for a, b in zip(n4v, prod)])}")
    if seeds is None:
        print("  問題ごと (n4 / 積 が大きい順):")
        for p in sorted(Q, key=lambda p: rows[p]["n4"] - sum(rows[p][a] for a in "phwb"), reverse=True)[:8]:
            print(f"    {p:22s} n4 {math.exp(rows[p]['n4']):.2f}  積 {math.exp(sum(rows[p][a] for a in 'phwb')):.2f}  " + " ".join(f"{a} {math.exp(rows[p][a]):.2f}" for a in "phwb"))
# 種ごとの向き (4 腕)
print("== 種ごとの向き (post/戻し、全問の相乗平均)")
for a in "phw":
    print(f"  {a}: " + ", ".join(f"種{s} {math.exp(sum(v)/len(v)):.3f}" for s in (1, 2, 3) for v in [[lr(ob4, a, p, {s}) for p in P if lr(ob4, a, p, {s}) is not None]]))
    same = [p for p in P if all((lr(ob4, a, p, {s}) or 0) > 0.03 for s in (1, 2, 3))]; same2 = [p for p in P if all((lr(ob4, a, p, {s}) or 0) < -0.03 for s in (1, 2, 3))]
    print(f"     3 種とも post が遅い (>3%): {same}; 3 種とも post が速い: {same2}")
