"""集計: python analysis/prelcgdef_20261209/summ.py res_a.jsonl[+res_b.jsonl] ... → 標準出力 (Markdown)。
analysis/regprobe_20261208/summ.py をもとにした、PRELCG を既定にするかの判断材料の表。
- 比べる相手は同じファイル (= 同じ計算機) の中の D (既定)。D の無いファイル (N の腕だけのもの) は A を相手にする。
- 1 回ごと: 解く秒 T (解けなければ上限)。
- 腕ごと: 解けた数 (相手 → 腕)、ずらし 10 秒の幾何平均比 [95%] (問題ごとに種を平均してから)、
  大きく負ける問題 (問題ごとの比の大きい順に 3 つ、比 > 1 のものだけ)、
  前処理の秒 (PRETIME total の合計と、PRELCG summary の secs の合計・最大)。
- 誤答の疑い: 既知の値 (solu.json) との不一致、同じ組の相手との最適値の不一致・最適と実行不能の衝突。"""
import collections, json, math, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
SOLU = {}
for f in (WT / "analysis/rel240c_20261204/solu.json", WT / "analysis/candp2_20261203/solu.json"):
    if f.exists():
        for k, v in json.loads(f.read_text()).items(): SOLU.setdefault(k, v)
def st(r): return str(r["result"].get("status") or "").lower()
def solved(r): return st(r) in ("optimal", "infeasible") and (r["result"].get("time") or 1e9) <= r["tl"] + 1e-6
def T(r): return min(r["result"]["time"], r["tl"]) if solved(r) else r["tl"]
def same(a, b, tol=1e-6): return abs(a - b) <= tol * max(1.0, abs(a), abs(b))
def ext(r): return str(r["result"].get("ext") or "")
def pretime(r):
    m = re.search(r"PRETIME total=([0-9.]+)", ext(r)); return float(m.group(1)) if m else None
def plsecs(r):
    m = re.search(r"PRELCG summary: secs ([0-9.]+)", ext(r)); return float(m.group(1)) if m else 0.0


bad = []
rows = []
for fn in sys.argv[1:]:
    # 「a.jsonl+b.jsonl」は 1 つにまとめて数える (同じ (問題, 種) の腕は同じ計算機なので、組の比べは崩れない)
    R = {}
    for f1 in fn.split("+"):
        for l in open(f1):
            if l.strip():
                r = json.loads(l); R[(r["problem"], r["cfg"], r["seed"])] = r
    name = "+".join(Path(f1).name for f1 in fn.split("+"))
    for (p, c, s), r in R.items():
        so = SOLU.get(p, {})
        if st(r) == "optimal" and so.get("kind") == "opt" and not same(r["result"]["objective"], so["value"], 1e-6):
            bad.append(f"{name} {p} {c} 種 {s}: 目的値 {r['result']['objective']} ≠ 既知 {so['value']}")
        if st(r) == "infeasible" and so.get("kind") == "opt":
            bad.append(f"{name} {p} {c} 種 {s}: 実行不能と答えたが既知の最適値 {so['value']}")
    arms = sorted({c.rsplit("_", 1)[0] for (_, c, _) in R})
    ths = sorted({c.rsplit("_", 1)[1] for (_, c, _) in R})
    for th in ths:
        base = "D" if f"D_{th}" in {c for (_, c, _) in R} else "A"
        B = f"{base}_{th}"
        for arm in arms:
            if arm == base: continue
            N = f"{arm}_{th}"
            keys = sorted({(p, s) for (p, c, s) in R if c == N and (p, B, s) in R})
            if not keys: continue
            for p, s in keys:
                a, b = R[(p, N, s)], R[(p, B, s)]
                if st(a) == "optimal" and st(b) == "optimal" and not same(a["result"]["objective"], b["result"]["objective"], 1e-6):
                    bad.append(f"{name} {p} 種 {s}: {N} {a['result']['objective']} ≠ {B} {b['result']['objective']}")
                if {st(a), st(b)} == {"optimal", "infeasible"}:
                    bad.append(f"{name} {p} 種 {s}: {N} {st(a)} / {B} {st(b)}")
            byp = collections.defaultdict(list)
            for p, s in keys: byp[p].append(s)
            lg = {p: sum(math.log((T(R[(p, N, s)]) + 10) / (T(R[(p, B, s)]) + 10)) for s in ss) / len(ss) for p, ss in byp.items()}
            v = list(lg.values()); n = len(v); m = sum(v) / n
            h = 1.96 * (sum((x - m) ** 2 for x in v) / (n - 1)) ** 0.5 / n ** 0.5 if n > 1 else float("nan")
            sa = sum(solved(R[(p, N, s)]) for p, s in keys); sb = sum(solved(R[(p, B, s)]) for p, s in keys)
            lose = sorted(((x, p) for p, x in lg.items() if x > 0), reverse=True)[:3]
            def tsum(c, f): return sum((f(R[(p, c, s)]) or 0.0) for p, s in keys)
            pa, pb = tsum(N, pretime), tsum(B, pretime)
            pls = [plsecs(R[(p, N, s)]) for p, s in keys]
            rows.append((name, th, arm, base, len(keys), n, sb, sa, math.exp(m), math.exp(m - h), math.exp(m + h),
                         ", ".join(f"{p} {math.exp(x):.2f}" for x, p in lose) or "-", pb, pa, sum(pls), max(pls)))

print("# PRELCG を既定にするかの判断材料の集計\n")
print("| ファイル | 腕 (相手) | 組 / 問題 | 解けた (相手 → 腕) | ずらし 10 秒の比 [95%] | 大きく負ける問題 (比) | 前処理の秒の和 (相手 → 腕) | PRELCG の秒 和 / 最大 |")
print("|---|---|---|---|---|---|---|---|")
for (name, th, arm, base, k, n, sb, sa, r, lo, hi, lose, pb, pa, pls, plm) in rows:
    print(f"| {name} {th[1:]}T | {arm} ({base}) | {k} / {n} | {sb} → {sa} | {r:.3f} [{lo:.3f}, {hi:.3f}] | {lose} | {pb:.1f} → {pa:.1f} | {pls:.1f} / {plm:.2f} |")
print("\n## 誤答の疑い\n")
print("\n".join(f"- {b}" for b in bad) if bad else "なし")
