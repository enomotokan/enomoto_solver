"""README 3 節「メモリの並びの分」: 仕事の数えがほぼ同じ組だけで、秒 ÷ 仕事の比 (q ÷ ×1) を取る。python3 mem.py [仕事の差の許し (既定 0.03)] [ログの場所]
ログ (sblog) はコミットしない。読んだ値は mem.json に残す (あればそれを使う)。"""
import gzip, json, math, random, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent; TOL = float(sys.argv[1]) if len(sys.argv) > 1 else 0.03; J = D / "mem.json"
ALL = json.load(open(D / "problems.json")); R = {(r["p"], r["arm"], r["v"]): r for r in map(json.loads, open(D / "res.jsonl"))}
ARMS = [("en", v) for v in ("x1", "q3", "q4", "q5", "q6")] + [("s", v) for v in ("x1", "q4", "q5")]
if J.exists(): M = json.load(open(J))
else:
    M = {}
    for p in ALL:
        for a, v in ARMS:
            s = gzip.open(Path(sys.argv[2]) / f"{p}__{a}_{v}.log.gz", "rt", errors="replace").read(); r = R[p, a, v]
            pr = re.findall(r"PRELCG P: probing by the LCG.*?\(([\d.]+)s, ticks ([\d.e+]+)\)", s); lp = re.findall(r"root LP work: ([\d.]+) tick-s \((\d+) iters, ([\d.]+)s\)", s); t = re.findall(r"TICKS cpu ([\d.]+) total (\d+)", s)
            M[f"{p}|{a}|{v}"] = {"probe": [sum(float(x[0]) for x in pr), sum(float(x[1]) for x in pr) / 1e9], "rlp": [sum(float(x[2]) for x in lp), sum(float(x[0]) for x in lp)],
                                 "all": [r["time"], float(t[-1][0])] if t and r["status"] == "optimal" and r["time"] <= 60 else [0, 0]}
    json.dump(M, open(J, "w"), indent=0)
mean = lambda x: sum(x) / len(x)
def ci(x):
    if len(x) < 3: return f"({len(x)} 問)"
    g = random.Random(1); n = len(x); b = sorted(sum(g.choices(x, k=n)) / n for _ in range(10000)); return "%.3f [%.3f, %.3f]" % tuple(math.exp(t) for t in (mean(x), b[250], b[9749]))
def cmp(st, a, base, vs, lo):
    o = {}
    for p in ALL:
        s0, w0 = M[f"{p}|{a}|{base}"][st]; z = []
        for v in vs:
            s1, w1 = M[f"{p}|{a}|{v}"][st]
            if min(s0, s1) >= lo and min(w0, w1) > 0 and abs(math.log(w1 / w0)) <= TOL: z.append(math.log(s1 / w1) - math.log(s0 / w0))
        if z: o[p] = mean(z)
    return o
print(f"仕事の差 {TOL:.0%} 以内の組だけ、秒 ÷ 仕事の比 (問題ごとに平均してから幾何平均)\n\n| 段 | 比 | 問題の数 | 値 |\n|---|---|---|---|")
T = {}
for st, n, lo in (("probe", "前処理の探り", 0.3), ("rlp", "根の LP", 0.3), ("all", "全体 (仕事の数えの合計)", 1.0)):
    for t, a, b, vs in (("**既定 q4〜q6 ÷ ×1**", "en", "x1", ("q4", "q5", "q6")), ("既定 q4〜q6 ÷ q3 (並べ替えどうし)", "en", "q3", ("q4", "q5", "q6")), ("REORDER=s q4・q5 ÷ ×1", "s", "x1", ("q4", "q5")), ("REORDER=s q5 ÷ q4 (同じ道筋、測りの揺れ)", "s", "q4", ("q5",))):
        o = cmp(st, a, b, vs, lo); T[st, t] = o; print(f"| {n} | {t} | {len(o)} | {ci(list(o.values()))} |")
for st in ("probe", "rlp", "all"): print("\n既定 q4〜q6 ÷ ×1、" + st + ":", "、".join(f"{p} {math.exp(x):.2f}" for p, x in sorted(T[st, "**既定 q4〜q6 ÷ ×1**"].items(), key=lambda t: -t[1])))
print("\nREORDER=s ÷ 既定 (同じ並びどうし、仕事の差が許しの内)\n\n| 段 | 並び | 問題の数 | 値 |\n|---|---|---|---|")
for st, lo in (("probe", 0.3), ("rlp", 0.3), ("all", 1.0)):
    for t, vs in (("×1", ("x1",)), ("q4・q5", ("q4", "q5"))):
        o = []
        for p in ALL:
            z = []
            for v in vs:
                (s0, w0), (s1, w1) = M[f"{p}|en|{v}"][st], M[f"{p}|s|{v}"][st]
                if min(s0, s1) >= lo and min(w0, w1) > 0 and abs(math.log(w1 / w0)) <= TOL: z.append(math.log(s1 / w1) - math.log(s0 / w0))
            if z: o.append(mean(z))
        print(f"| {st} | {t} | {len(o)} | {ci(o)} |")
A = [p for p in ALL if all(M[f"{p}|en|{v}"]["all"][1] > 0 for v in ("x1", "q4", "q5", "q6"))]; g = lambda p, v, i: math.log(M[f"{p}|en|{v}"]["all"][i])
print(f"\nD の分解 (×1・q4〜q6 がすべて解けた {len(A)} 問、秒に 10 を足さない): 秒 = 仕事 × (秒 ÷ 仕事)\n")
for t, f in (("秒", lambda p, v: g(p, v, 0)), ("仕事", lambda p, v: g(p, v, 1)), ("秒 ÷ 仕事", lambda p, v: g(p, v, 0) - g(p, v, 1))): print(f"- {t}: {ci([mean([f(p, v) for v in ('q4', 'q5', 'q6')]) - f(p, 'x1') for p in A])}")
