"""腕ごとの比べ: python3 arms.py → 1. 当方の腕と HiGHS の、同じ秒での根のカットの後の g (木に入った後は終わりの g も)  2. 同じ根から  3. HiGHS のカットを 1 種類ずつ切る"""
import collections, gzip, json, math, re, statistics as st
from pathlib import Path
import split as S
import logparse as L
D = Path(__file__).resolve().parent; R = {}
for k in "1234":
    for l in open(D / f"res{k}.jsonl"): r = json.loads(l); R[r["p"], r["q"], r["arm"]] = r
f = lambda x: "-" if x is None or not math.isfinite(x) else f"{x:.4g}"  # noqa: E731
def root_ours(p, q, a):
    t = gzip.open(D / f"logs/{p}_q{q}_{a}.log.gz", "rt", errors="replace").read(); h = t.split("TRSTAT: tree start")[0]
    c = [(float(s), float(v), int(n)) for n, v, s in re.findall(r"MIP: cut round \d+: (\d+) cuts .*obj ([-\d.e+]+) \(([\d.]+)s\)", h)]
    if not c: return []
    sg = -1 if abs(-c[-1][1] - S.Z[p]) < abs(c[-1][1] - S.Z[p]) else 1; b = math.inf; o = []
    for s, v, n in c: b = min(b, S.g(p, sg * v)); o.append((s, b, n))
    return o
def curve_h(p, q, a): return [(x[0], S.g(p, x[1]), x[3]) for x in L.highs(D / f"logs/{p}_q{q}_{a}.log.gz")["pts"]]
at = lambda c, t: min((g for s, g, *_ in c if s <= t), default=math.inf)  # noqa: E731
print("## 1. 当方の腕 (根のカットのラウンドの値の g)\n\n| 問題 | 並び | 腕 | ラウンド | 足した本数 | 根のカットの終わりの秒 | その g | HiGHS の同じ秒の g | 既定の根の終わり (秒, g) | 終わりの g (秒) | HiGHS の同じ秒 |\n|---|---|---|---|---|---|---|---|---|---|---|")
for (p, q, a), r in sorted(R.items()):
    if r["s"] != "ours" or a in ("def", "same"): continue
    c, d, h = root_ours(p, q, a), root_ours(p, q, "def"), curve_h(p, q, "highs")
    if c: print(f"| {p} | {q} | {a} | {len(c)} | {sum(x[2] for x in c)} | {c[-1][0]:.0f} | {f(c[-1][1])} | {f(at(h, c[-1][0]))} | {d[-1][0]:.0f}, {f(d[-1][1])} | {f(S.g(p, r['bound']))} ({r['tl']}) | {f(at(h, r['tl']))} |")
print("\n## 2. 同じ根 (HiGHS の根の終わりの問題、カットの行つき。150 秒)\n\n| 問題 | 並び | g 当方 | HiGHS | HiGHS 再スタート切 | ノード 当 / H / H切 | 状態 |\n|---|---|---|---|---|---|---|")
for p, q in sorted({(k[0], k[1]) for k in R if k[2] == "same"}):
    x = [R[p, q, a] for a in ("same", "sameh", "samehnr")]
    print(f"| {p} | {q} | " + " | ".join(f(S.g(p, y["bound"])) for y in x) + " | " + " / ".join(str(y["nodes"]) for y in x) + " | " + " / ".join(y["status"][:10] for y in x) + " |")
print("\n## 3. HiGHS のカットを 1 種類ずつ切る (再スタート切、根が終わる前後まで。終わりの g、並び 0・1・2)\n")
X = ("none", "impl", "clique", "tab", "path", "modk", "msched"); print("| 問題 (秒) | " + " | ".join(X) + " |\n|" + "---|" * 8)
for p in dict.fromkeys(k[0] for k in R if k[2].startswith("hoff")):
    print(f"| {p} ({R[p, 0, 'hoff_none']['tl']}) | " + " | ".join("・".join(f(S.g(p, R[p, q, "hoff_" + a]["bound"])) for q in (0, 1, 2)) for a in X) + " |")
