"""分担表と所要時間の見積もり: python plan.py 台の数 [--write] (--write で shards.json を書く)
- 分担は問題ごと。1 つの問題の全部の段・両方のソルバーを同じ台で回す (台の差が比べに入らない)。
- 見積もりの元は rel240f の def と rel240d の HiGHS の実時間 (wall)。並べ替えは元の並びと同じとみる。0 での回し直しは終わった回の時間の 2 割を足す (仮)。
- 段ごとの山を見て、4T の見積もりと 1T の見積もりの両方が偏らないように、大きい順に「4T と 1T の積みの、平均に対する比の大きい方」が小さい台へ入れる。"""
import glob, json, sys
from pathlib import Path
from cfg import PHASES, TL
D = Path(__file__).resolve().parent; P = json.loads((D / "problems.json").read_text())["all"]; W = {}
for g, c in (("rel240d_20261209", "highs"), ("rel240f_20261223", "def")):
    for f in sorted(glob.glob(str(D.parent / g / "res_s*.jsonl"))):
        for r in map(json.loads, filter(str.strip, open(f))):
            if r["cfg"].rsplit("_", 1)[0] == c and r.get("wall"): W[r["problem"], r["cfg"]] = (r["wall"], str(r["result"].get("status")).lower() in ("optimal", "infeasible"))
def est(p, th):
    s = 0.0
    for c in ("def", "highs"):
        w, ok = W.get((p, f"{c}_t{th}"), (TL + 30.0, False)); s += w * (1.2 if ok else 1.0)
    return s / 3600
def plan(K):
    n4, n1 = (sum(t == x for t, _ in PHASES) for x in (4, 1)); A = {p: (n4 * est(p, 4), n1 * est(p, 1)) for p in P}
    tot = [sum(a[i] for a in A.values()) / K for i in (0, 1)]; ld = [[0.0, 0.0] for _ in range(K)]; sh = [[] for _ in range(K)]
    for p in sorted(P, key=lambda p: -sum(A[p])):
        k = min(range(K), key=lambda j: max((ld[j][i] + A[p][i]) / tot[i] for i in (0, 1))); sh[k].append(p)
        for i in (0, 1): ld[k][i] += A[p][i]
    return sh, [(max(sum(est(p, th) for p in s) for s in sh)) for th, _ in PHASES]
if __name__ == "__main__":
    ks = [int(x) for x in sys.argv[1:] if x.isdigit()] or [1, 2, 3, 4, 6, 8]
    print("台の数ごとの、各段の時間 (一番遅い台、時間) と積み上げ。右は台が 1.3 倍遅いとき"); print("| 台 | " + " | ".join(f"{t}T {'並べ替え' if q else '元'}" for t, q in PHASES) + " | 4T まで | 全部 | 全部 (1.3 倍) |"); print("|---" * (len(PHASES) + 4) + "|")
    for K in ks:
        sh, h = plan(K); print(f"| {K} | " + " | ".join(f"{x:.1f}" for x in h) + f" | {h[0] + h[1]:.1f} | {sum(h):.1f} | {1.3 * sum(h):.1f} |")
    if "--write" in sys.argv: (D / "shards.json").write_text(json.dumps(plan(ks[0])[0], ensure_ascii=False) + "\n"); print("shards.json:", [len(s) for s in plan(ks[0])[0]])
