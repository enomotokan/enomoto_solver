"""SBEARN の式 (稼ぎ = ノードの平均の反復 × (節約の割合の和 × 2 (深さ+1) + 切れた子)) が、今の予算の項 (0.125 倍)・HiGHS の項 (0.5 倍) に届くのに要る深さの平均。
def の腕の数えから。平均の深さはログにないので逆算する。python3 earn.py"""
import io, contextlib
with contextlib.redirect_stdout(io.StringIO()): from ana import *
print("| 問題 | ノードの反復 | 強分枝の反復 | 節約の割合の和 | 切れた子 | 切れた子だけの稼ぎ÷0.125 倍の項 | 0.125 倍に届く深さ | 0.5 倍に届く深さ |\n|" + "---|" * 8)
for p in P:
    D = [dyn("def", p, s) for s in (1, 2, 3)]; d = {k: sum(x[k] for x in D) / 3 for k in D[0]}
    a = d["sbq_nodeiter"] / (sum(R[p, s, "def"]["nodes"] for s in (1, 2, 3)) / 3); f = d["sbq_frac_e6"] / 1e6; N = d["sbq_nodeiter"]
    z = lambda q: max(0, (q * N / a - d["sbq_cut"]) / (2 * f) - 1) if f else float("inf")
    print(f"| {p} | {N:.0f} | {d['sbq_iter']:.0f} | {f:.1f} | {d['sbq_cut']:.0f} | {d['sbq_cut']*a/(.125*N):.2f} | {z(.125):.0f} | {z(.5):.0f} |")
