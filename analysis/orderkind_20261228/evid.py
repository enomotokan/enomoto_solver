"""門 h の証拠を 1 つの表に。合成 (108 問) と実測 (29 問) の問題の重なりを確かめる。python3 evid.py > evid.txt
合成: ../reorder_20261227 の res_ro_t1 (P58)・res_ow3_t1 (組 A) で、門が開けば s、閉じれば既定 (×1・q1・q2)。実測: res_conf_t1 + res_q78_t1 (×1・q5〜q8)。
1T の実測は元の版の値と、chromaticindex1024-7 の ×1 だけ直した版 (res_x1fix、種 2〜5 の平均) に替えた値。まとめた値は問題単位で、×1 に 1/3・q に 2/3。"""
import json, math, random
ok = lambda r: r["result"]["status"].lower() == "optimal"; sec = lambda r: math.log((r["result"]["time"] if ok(r) else r["tl"]) + 10)
L = lambda f: list(map(json.loads, open(f))); H = json.load(open("decide_h.json")); P2 = json.load(open("problems2.json")); C = json.load(open("problems_conf.json"))
def ci(v):
    n = len(v); rnd = random.Random(1); b = sorted(sum(v[rnd.randrange(n)] for _ in v) / n for _ in range(10000)); return f"{math.exp(sum(v)/n):.3f} [{math.exp(b[249]):.3f}, {math.exp(b[9749]):.3f}] ({n} 問)"
S = {}
for f, d, s in (("res_ro_t1", "ro_def", "ro_s"), ("res_ow3_t1", "ow3_def", "ow3_s")):
    R = {(r["tag"], r["problem"]): sec(r) for r in L(f"../reorder_20261227/{f}.jsonl") if r["seed"] == 1}
    for (t, q) in list(R):
        if t == d and (s, q) in R and q in H: S[q] = 0.0 if H[q] == "original" else R[s, q] - R[d, q]
R = {(r["tag"][3:], r["problem"]): sec(r) for f in ("res_conf_t1", "res_q78_t1") for r in L(f + ".jsonl")}; M = {q: R["h", q] - R["def", q] for t, q in R if t == "h"}
F = {(r["tag"][3:], r["seed"]): sec(r) for r in L("res_x1fix_t1.jsonl")}; fx = sum(F["h", k] - F["def", k] for k in (2, 3, 4, 5)) / 4
def split(D, over={}):
    p = sorted({q.split("__")[0] for q in D}); a = {x: over.get(x, D[x]) for x in p}; b = {x: (lambda v: sum(v) / len(v))([D[q] for q in D if q.startswith(x + "__q")]) for x in p}
    return a, b, {x: a[x] / 3 + 2 / 3 * b[x] for x in p}
A, B = split(S), split(M); B2 = split(M, {"chromaticindex1024-7": fx}); ps, pm = set(A[0]), set(B[0])
print("合成の問題", len(ps), "実測の問題", len(pm), "重なり", sorted(ps & pm), "| P58・組 A の重なり", 108 - len(P2))
for n, x in (("合成 (門が開けば s)", A), ("実測、元の版", B), ("実測、×1 の chromaticindex1024-7 だけ直した版", B2)): print(n, "| ×1", ci(list(x[0].values())), "| q", ci(list(x[1].values())), "| 主", ci(list(x[2].values())))
for n, y in (("合成 + 実測 (元の版)", B), ("合成 + 実測 (直した版)", B2)): print(n, *(f"| {k} " + ci(list(A[i].values()) + list(y[i].values())) for i, k in enumerate(("×1", "q", "主"))))
