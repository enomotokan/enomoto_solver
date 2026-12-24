"""P58 の集計: python3 ana_p58.py 結果.jsonl → 比 入/切 ((秒+10) の相乗平均、時間切れは上限、問題で引き直す bootstrap 95%)、解けた数、食い違い、照合落ち、1 反復の秒"""
import json, math, random, sys
R = {}
for r in map(json.loads, open(sys.argv[1])): R[r["problem"], r["seed"], r["arm"]] = r
K = sorted({k[:2] for k in R if k[:2] + ("on",) in R and k[:2] + ("off",) in R})
OK = ("optimal", "infeasible")
sec = lambda r: r["time"] if r["status"] in OK else r["tl"]
lr = lambda k: math.log((sec(R[k + ("on",)]) + 10) / (sec(R[k + ("off",)]) + 10))
def show(name, ks, one=lambda k: False):
    by = {}
    for k in ks: by.setdefault(k[0], []).append(0.0 if one(k) else lr(k))
    if not by: return
    m = [sum(v) / len(v) for v in by.values()]; rng = random.Random(1)
    b = sorted(sum(rng.choices(m, k=len(m))) / len(m) for _ in range(10000))
    print(f"{name}: 比 {math.exp(sum(m)/len(m)):.3f} [{math.exp(b[250]):.3f}, {math.exp(b[9750]):.3f}] ({len(by)} 問 {len(ks)} 組)")
D0 = lambda k: R[k + ("on",)]["pd"][3] == 0
print("組", len(K), "kept 0", sum(map(D0, K)), "pd なし", sum(R[k + (a,)]["pd"] is None for k in K for a in ("on", "off")))
for s in sorted({k[1] for k in K}): show(f"種 {s}", [k for k in K if k[1] == s])
show("全部", K); show("kept 0 を除く", [k for k in K if not D0(k)])
sn = lambda k, a: (R[k + (a,)]["nodes"], R[k + (a,)]["it"])
SAME = [k for k in K if not R[k + ("off",)].get("skipped") and all(R[k + (a,)]["status"] in OK for a in ("on", "off")) and sn(k, "on") == sn(k, "off")]
print("切も回して道筋が同じ (ノードと反復が一致):", len(SAME)); show("  その組の比", SAME)
show("同じ道筋を 1 と数えた全部", K, lambda k: k in SAME)
for a in ("on", "off"): print(a, "解けた数", sum(R[k + (a,)]["status"] in OK for k in K), "照合落ち計", sum(R[k + (a,)]["pd"][0] for k in K), "落ちのある組", sum(R[k + (a,)]["pd"][0] > 0 for k in K))
for k in K:
    x, y = R[k + ("on",)], R[k + ("off",)]
    if x["status"] != y["status"]: print("状態が違う", k, x["status"], y["status"])
    if x["status"] == y["status"] == "optimal" and abs(x["objective"] - y["objective"]) > 1e-4 * max(1, abs(y["objective"])): print("目的値の食い違い", k, x["objective"], y["objective"])
    for u, v in ((x, y), (y, x)):
        if u["status"] == "infeasible": print("実行不能の答え", k, u["arm"])
print("差の大きい組 (|比-1| > 0.1): 問題 種 切秒 入秒 比 照合落ち切/入 反復切/入 kept")
for k in sorted(K, key=lr):
    if abs(lr(k)) > 0.0953:
        x, y = R[k + ("on",)], R[k + ("off",)]; print(f"  {k[0]} {k[1]} {sec(y):.1f} {sec(x):.1f} {math.exp(lr(k)):.2f} {y['pd'][0]}/{x['pd'][0]} {y['it'][0]}/{x['it'][0]} {x['pd'][3]}")
