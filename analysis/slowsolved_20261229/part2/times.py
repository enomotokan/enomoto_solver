"""最初と最後の解の時刻の表 (求解の始めからの秒): python3 times.py > times.md。当方の最初は結果の first_solution_time、最後は「new incumbent」の最後の改善。HiGHS は求解ログの記号つきの行 (Src) から"""
import gzip, json, re
from pathlib import Path
D = Path(__file__).resolve().parent; R = {(r["p"], r["q"], r["th"], r["who"]): r for r in map(json.loads, open(D / "res.jsonl"))}
def lines(p, q, t, w):
    f = sorted((D / "logs").glob(f"{p}__q{q}_{t}t_{w}_*.log.gz")); return gzip.open(f[0], "rt", errors="replace").read().splitlines() if f else []
def ours(p, q, t):
    r = R[p, q, t, "ours"]; L = lines(p, q, t, "ours"); off = float(re.match(r"\[ *([\d.]+)", [l for l in L if "] RES " in l][-1])[1]) - r["time"]; best = float("inf"); last = None
    for l in L:
        m = re.match(r"\[ *([\d.]+)\] MIP: new incumbent (\S+)", l)
        # 成分ごとの値 (snp) は全体の値と比べられないので、最後の値から 5 割より離れたものは除く
        if m and abs(float(m[2]) - r["objective"]) <= 0.5 * abs(r["objective"]) and float(m[2]) < best - 1e-7 * abs(best if best < 1e99 else 1): best = float(m[2]); last = (float(m[1]) - off, best)
    return r.get("first"), last, r["time"]
def highs(p, q, t):
    S = []
    for l in lines(p, q, t, "highs"):
        T = l.split("]", 1)[1].split() if "]" in l else []
        # 並び: 記号 処理済み 待ち 葉 割合% 下界 解 ギャップ ...
        if len(T) > 8 and re.fullmatch("[A-Za-z]", T[0]) and T[1].isdigit() and T[4].endswith("%"): S.append((float(T[-1].rstrip("s")), float(T[6])))
    b = float("inf"); last = None
    for s, v in S:
        if v < b - 1e-7 * abs(b if b < 1e99 else 1): b = v; last = (s, v)
    return (S[0][0] if S else None), last, R[p, q, t, "highs"]["time"]
f = lambda x: "—" if x is None else f"{x:.1f}"; g = lambda x: "—" if x is None else f"{x[0]:.1f} ({x[1]:.7g})"
print("| 問題 | T | 並び | 当方 最初 | 当方 最後 (値) | 当方 終わり | HiGHS 最初 | HiGHS 最後 (値) | HiGHS 終わり |\n|---|---|---|---|---|---|---|---|---|")
for (p, q, t, w) in sorted(R, key=lambda k: (k[0], k[2], k[1])):
    if w == "ours": a, h = ours(p, q, t), highs(p, q, t); print(f"| {p} | {t} | q{q} | {f(a[0])} | {g(a[1])} | {f(a[2])} | {f(h[0])} | {g(h[1])} | {f(h[2])} |")
