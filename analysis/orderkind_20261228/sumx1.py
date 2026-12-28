"""×1 の損の確かめと q7・q8 の集計 (計測の前に作成)。python3 sumx1.py x1 | q78
(秒+10) の対数の比を問題ごとに平均し、95% は問題単位の選び直し (10000 回、種 1)。時間切れは上限の秒。"""
import json, math, random, sys
ok = lambda r: r["result"]["status"].lower() == "optimal"
sec = lambda r: r["result"]["time"] if ok(r) else r["tl"]
load = lambda f: {(r["tag"][3:], r["problem"], r["seed"]): r for r in map(json.loads, open(f))}
def d(R, p, s): return math.log((sec(R["h", p, s]) + 10) / (sec(R["def", p, s]) + 10))
def ci(rows):  # rows = [(値, 重み)]
    n = len(rows); rnd = random.Random(1); w = lambda t: sum(v * k for v, k in t) / sum(k for _, k in t)
    b = sorted(w([rows[rnd.randrange(n)] for _ in range(n)]) for _ in range(10000))
    return f"{math.exp(w(rows)):.3f} [{math.exp(b[249]):.3f}, {math.exp(b[9749]):.3f}] 問題 {n}"
def common(R):
    print("解けた 既定→h", sum(ok(r) for k, r in R.items() if k[0] == "def"), "→", sum(ok(r) for k, r in R.items() if k[0] == "h"), "本数", len(R))
    print("落ちなど", [(k, r["result"]["status"]) for k, r in R.items() if r["result"]["status"].lower() not in ("optimal", "time_limit")])
    K = {k[1:] for k in R if k[0] == "h"}
    print("目的の不一致", [k for k in K if ok(R[("h",) + k]) and ok(R[("def",) + k]) and abs(R[("h",) + k]["result"]["objective"] - R[("def",) + k]["result"]["objective"]) > 1e-5 * max(1, abs(R[("def",) + k]["result"]["objective"]))])
if sys.argv[1] == "x1":
    R = load("res_x1_t1.jsonl"); P = json.load(open("problems_x1.json")); common(R)
    m = lambda p, ss: sum(d(R, p, s) for s in ss) / len(ss)
    a = [(m(p, (2, 3, 4, 5)), 1) for p in P["r8"]]; b = [(m(p, (1, 2)), 1) for p in P["new"]]
    print("主 (前半+後半、開いた問題)", ci(a + b)); print("前半", ci(a))
    if b:
        print("後半", ci(b)); print("後半 種 2 だけ", ci([(d(R, p, 2), 1) for p in P["new"]]))
    print("前半を 29 問に薄めた", ci(a + [(0.0, 1)] * (29 - len(a))))
    # 後半: 240 問のうち既定が 60 秒以内に解けた問題の全部に薄める。開いた問題は前半の 8 問と新しい問題の値を使い、P58・組 A で開いた問題は値が無いので数えない
    So, Op = P["solved240"], set(P["open240"]); v = {p: x for p, (x, _) in zip(P["r8"] + P["new"], a + b)}
    print("値の無い開いた問題 (240 問のうち 60 秒以内)", [p for p in So if p in Op and p not in v])
    print("240 問のうち 60 秒以内に解けた問題に薄めた", ci([(v[p] if p in Op else 0.0, 1) for p in So if p not in Op or p in v]))
    for p in P["r8"] + P["new"]:
        ss = (2, 3, 4, 5) if p in P["r8"] else (1, 2); print(p, " ".join(f"s{s} " + "→".join(f"{sec(R[t, p, s]):.1f}" if ok(R[t, p, s]) else "TL" for t in ("def", "h")) for s in ss), f"比 {math.exp(m(p, ss)):.3f}")
else:
    R = load("res_q78_t1.jsonl"); common(R); R.update({k: r for k, r in load("res_conf_t1.jsonl").items() if k[0] != "s"}); P = json.load(open("problems_conf.json"))
    D = {p: {x: d(R, p + x, 1) for x in ("", "__q5", "__q6", "__q7", "__q8")} for p in P}; q = lambda p, xs: sum(D[p][x] for x in xs) / len(xs)
    print("主 (×1 に 1/3、q5〜q8 に 2/3)", ci([(D[p][""] / 3 + 2 / 3 * q(p, ("__q5", "__q6", "__q7", "__q8")), 1) for p in P]))
    print("q7・q8 だけ", ci([(q(p, ("__q7", "__q8")), 1) for p in P])); print("q5〜q8", ci([(q(p, ("__q5", "__q6", "__q7", "__q8")), 1) for p in P]))
    for p in P: print(p, " ".join(f"{x[2:] or '×1'} " + "→".join(f"{sec(R[t, p + x, 1]):.1f}" if ok(R[t, p + x, 1]) else "TL" for t in ("def", "h")) for x in D[p]))
