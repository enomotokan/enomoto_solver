"""根だけの 18 問の並べ直しの腕 (札 ow_rcm、README_ow.md 6 節): 全体の比、段の合計、同じ仕事あたりの秒、仕事の差と 1 仕事の秒の差の分け"""
import gzip, json, math, random, re
from pathlib import Path
D = Path(__file__).resolve().parent; R = {}; P = []
for r in map(json.loads, open(D / "res_owrcm_t1.jsonl")):
    p, _, v = r["problem"].partition("__"); R[p, v] = r["result"]; P += [p] if p not in P else []
V = ["", "R", "q1", "q1R", "q2", "q2R"]; ok = lambda r: r["status"] == "optimal"; sec = lambda r: (min(r["time"], 60) if ok(r) else 60.0) + 10
def ci(x):
    x = [t for t in x if t == t]; rng = random.Random(1); n = len(x); b = sorted(sum(rng.choices(x, k=n)) / n for _ in range(10000))
    return "%.3f [%.3f, %.3f]" % tuple(math.exp(t) for t in (sum(x) / n, b[250], b[9749])) + (f" ({n} 問)" if n < len(P) else "")
L = lambda p, v: math.log(sec(R[p, v])); m = lambda f, p, vs: sum(f(p, v) for v in vs) / len(vs)
print(f"{len(P)} 問、(秒+10) の比\n\n| 比 | 値 |\n|---|---|")
for n, a, b in (("q の平均 / ×1", ["q1", "q2"], [""]), ("R / ×1", ["R"], [""]), ("qR の平均 / q の平均", ["q1R", "q2R"], ["q1", "q2"]), ("qR の平均 / ×1", ["q1R", "q2R"], [""]), ("qR の平均 / R", ["q1R", "q2R"], ["R"])):
    print(f"| {n} | {ci([m(L, p, a) - m(L, p, b) for p in P])} |")
print("\n目的値の食い違い:", [p for p in P if (o := [R[p, v]["objective"] for v in V if ok(R[p, v])]) and max(o) - min(o) > 1e-6 * max(1, abs(o[0]))] or "なし", "、状態", {r["status"] for r in R.values()})
F = lambda pat, s: [x if isinstance(x, tuple) else (x,) for x in re.findall(pat, s)]; T = {}
for p in P:
    for v in V:
        s = gzip.open(D.parent / "removeC_20261224/logs" / f"ow_rcm_{p}{'__' + v if v else ''}_s1.log.gz", "rt").read(); o = {"all": (min(R[p, v]["time"], 60.0), 1.0)}
        x = F(r"MIP_FOLD: .*? in ([\d.]+)s", s); o["fold"] = (float(x[0][0]), 1.0) if x else (0, 0)
        x = F(r"symmetry: refinement ([\d.]+)s, work (\d+)", s); o["sym"] = (float(x[0][0]), float(x[0][1]) / 1e9) if x else (0, 0)
        x = F(r"PRELCG P: probing by the LCG.*?\(([\d.]+)s, ticks ([\d.e+]+)\)", s); o["probe"] = (sum(float(a) for a, _ in x), sum(float(b) for _, b in x) / 1e9)
        x = F(r"root LP work: ([\d.]+) tick-s \((\d+) iters, ([\d.]+)s\)", s); o["rootlp"] = (sum(float(a[2]) for a in x), sum(float(a[1]) for a in x) / 1e3)
        e = F(r"MIP:\s+([\d.]+)s nodes\s+\d+ open", s); o["solve"] = (float(e[-1][0]), 1.0) if e else (0, 0); o["pre"] = (o["all"][0] - o["solve"][0], 1.0)
        T[p, v] = o
N = {"all": "全体", "pre": "前処理 (awarau は全体)", "fold": "うち FOLD", "sym": "うち対称の最初の細分", "probe": "うち探り", "solve": "解く段", "rootlp": "うち根の LP"}
print("\n段ごとの秒の合計\n\n| 段 | " + " | ".join(v or "×1" for v in V) + " |\n|" + "---|" * 7)
for k in N: print(f"| {N[k]} | " + " | ".join(f"{sum(T[p, v][k][0] for p in P):.1f}" for v in V) + " |")
print("\n仕事の数え 1 単位の秒の比 (秒 0.05 以上の問題だけ)。仕事: FOLD = 1 回、細分・探り = 数え、根の LP = 反復\n\n| 段 | q / ×1 | R / ×1 | qR / q |\n|---|---|---|---|")
def rate(k, p, v):
    s, w = T[p, v][k]; return math.log(s / w) if s >= 0.05 and w else math.nan
for k in ("fold", "sym", "probe", "rootlp"):
    row = [[m(lambda p, v: rate(k, p, v), p, a) - m(lambda p, v: rate(k, p, v), p, b) for p in P] for a, b in ((["q1", "q2"], [""]), (["R"], [""]), (["q1R", "q2R"], ["q1", "q2"]))]
    print(f"| {N[k]} | " + " | ".join(ci(x) if any(t == t for t in x) else "-" for x in row) + " |")
print("\nq の増えた秒の分け (仕事の差 × ×1 の 1 仕事の秒 + 残り)\n\n| 段 | 増えた秒 | 仕事の差 | 1 仕事の秒の差 |\n|---|---|---|---|")
for k in ("fold", "sym", "probe", "rootlp"):
    dt = dw = 0
    for p in P:
        s0, w0 = T[p, ""][k]
        for v in ("q1", "q2"):
            s, w = T[p, v][k]; dt += (s - s0) / 2; dw += (w - w0) * (s0 / w0 if w0 else 0) / 2
    print(f"| {N[k]} | {dt:+.1f} | {dw:+.1f} | {dt - dw:+.1f} |")
print("\n| 問題 | " + " | ".join(v or "×1" for v in V) + " |\n|" + "---|" * 7)
for p in sorted(P, key=lambda p: L(p, "") - m(L, p, ["q1", "q2"])): print(f"| {p} | " + " | ".join(f"{R[p, v]['time']:.1f}" if ok(R[p, v]) else "TL" for v in V) + " |")
Q = [p for p in P if p != "chromaticindex256-8"]
print("\n(結果を見てから) chromaticindex256-8 を除いた 17 問: qR / q", ci([m(L, p, ["q1R", "q2R"]) - m(L, p, ["q1", "q2"]) for p in Q]), "、qR / ×1", ci([m(L, p, ["q1R", "q2R"]) - L(p, "") for p in Q]), "、R / ×1", ci([L(p, "R") - L(p, "") for p in Q]), "、q / ×1", ci([m(L, p, ["q1", "q2"]) - L(p, "") for p in Q]))
print("qR が q より 5% 以上速い・遅い問題:", sum(m(L, p, ["q1R", "q2R"]) - m(L, p, ["q1", "q2"]) < -math.log(1.05) for p in P), sum(m(L, p, ["q1R", "q2R"]) - m(L, p, ["q1", "q2"]) > math.log(1.05) for p in P))
print("\n根の LP の 1 反復のミリ秒 (反復)\n\n| 問題 | " + " | ".join(v or "×1" for v in V) + " |\n|" + "---|" * 7)
for p in P:
    if T[p, ""]["rootlp"][0] > 1: print(f"| {p} | " + " | ".join(f"{T[p, v]['rootlp'][0] / max(T[p, v]['rootlp'][1], 1e-9):.2f} ({T[p, v]['rootlp'][1] * 1e3:.0f})" for v in V) + " |")
print("\n解く段のうち根の LP を除いた秒 (差 1 秒以上)\n\n| 問題 | " + " | ".join(v or "×1" for v in V) + " |\n|" + "---|" * 7)
for p in P:
    x = [T[p, v]["solve"][0] - T[p, v]["rootlp"][0] for v in V]
    if max(x) - min(x) > 1: print(f"| {p} | " + " | ".join(f"{t:.1f}" for t in x) + " |")
