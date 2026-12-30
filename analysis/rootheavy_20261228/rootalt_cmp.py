"""rootalt.py の根の LP の秒を def と qt で比べる: python3 rootalt_cmp.py <出力.jsonl> [差の一覧の出力]
勝った側は反復の数で決める (def と同じなら二段解法、違えば内点法 + クロスオーバー)。片方だけ秒がない組は、根の LP が 300 秒で終わらなかったものとして 300 秒と置く。
差の一覧 = 速い方の秒に対して 1.25 倍以上かつ 5 秒以上の差 (最後まで解く確かめの対象)"""
import json, math, random, sys
D = {}
for r in map(json.loads, open(sys.argv[1])):
    if "@" not in r["arm"]: D.setdefault(r["p"], {})[r["arm"]] = r
L, N, F = [], [], []
for p, d in D.items():
    if len(d) < 2: continue
    a, b = d["def"], d["qt"]; x, y = a.get("sec"), b.get("sec")
    if x is None and y is None: N.append(p); continue
    w = "同" if a.get("it") == b.get("it") else "内"; L.append((p, x or 300, y or 300, w if x and y else "内" if y else "同"))
def g(M): return math.exp(sum(math.log((y + 1) / (x + 1)) for _, x, y, _ in M) / len(M))
def s(n, M):
    if not M: return
    random.seed(1); B = sorted(g(random.choices(M, k=len(M))) for _ in range(4000)); print(f"| {n} | {len(M)} | {g(M):.3f} ({B[100]:.3f}〜{B[3899]:.3f}) | {sum(m[1] for m in M):.0f} → {sum(m[2] for m in M):.0f} |")
s("全部", L); s("二段解法の勝ち", [m for m in L if m[3] == "同"]); s("内点法側の勝ち", [m for m in L if m[3] == "内"])
for lo, hi in ((0, 10), (10, 30), (30, 100), (100, 301)): s(f"今の既定で {lo}〜{hi} 秒", [m for m in L if lo <= m[1] < hi])
for m in sorted(L, key=lambda m: m[2] / m[1]):
    k = abs(m[1] - m[2]) >= 5 and max(m[1], m[2]) >= 1.25 * min(m[1], m[2]); print(*m, "*" if k else ""); F += [m[0]] * k
print("どちらも根の LP の秒なし:", *N); print("差の出た問題", len(F))
if len(sys.argv) > 2: open(sys.argv[2], "w").write("\n".join(sorted(F)) + "\n")
