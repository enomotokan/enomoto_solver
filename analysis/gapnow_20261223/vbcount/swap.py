"""カットの採用の入れ替わりと、両方を試すときの手間 (種 1〜3、最初の根の最後の周): python3 swap.py"""
import io, contextlib
with contextlib.redirect_stdout(io.StringIO()): from multi import *
from statistics import median
last = lambda r, a: ([x for x in r[a]["vbn"] if x[0] == 0] or [None])[-1]
A = [v[s] for v in F.values() for s in v if last(v[s], "vb") and last(v[s], "def")]
U = [r for r in A if last(r, "vb")[5]]
print("組", len(A), "印つきを 1 本以上選んだ組", len(U), "問題", len({r["problem"] for r in U}))
sh = [last(r, "vb")[5] / (last(r, "vb")[4] + last(r, "vb")[5]) for r in U]; gs = [last(r, "vb")[9] / (last(r, "vb")[8] + last(r, "vb")[9]) for r in U if last(r, "vb")[8] + last(r, "vb")[9] > 0]
print(f"選んだうち印つき: 平均 {mean(sh):.2f} 中央 {median(sh):.2f} / 伸びのうち印つき: 平均 {mean(gs):.2f} 中央 {median(gs):.2f}")
tot = lambda i: [sum(last(r, "vb")[j] for r in U) for j in i]
c, h, a = tot((2, 3)), tot((4, 5)), tot((6, 7)); print("和 (使わない/使う) 候補", c, "選んだ", h, "張りつき", a)
print("選んだ本数 vb/def", f"{S.gm([(sum(last(r,'vb')[4:6])+1)/(sum(last(r,'def')[4:6])+1) for r in U]):.2f}", "分離の手間", f"{S.gm([last(r,'vb')[10]/last(r,'def')[10] for r in U if last(r,'vb')[10] and last(r,'def')[10]]):.2f}", "LP の反復", f"{S.gm([(last(r,'vb')[12]+1)/(last(r,'def')[12]+1) for r in U]):.2f}", "根の手間", f"{S.gm([S.tick(r,'vb')/S.tick(r,'def') for r in U]):.2f}", "根の秒", f"{S.gm([(r['vb']['time']+1)/(r['def']['time']+1) for r in U]):.2f}")
w = [[x for x in r["def"]["vbn"] if x[0] == 0] for r in A]
for k in (1, 2): print(f"最初の {k} 周の分離の手間 ÷ 最初の根の分離の手間: 中央 {median(x[min(k,len(x))-1][10]/x[-1][10] for x in w if x[-1][10]):.2f}、最初の {k} 周の秒 ÷ 根の秒: 中央 {median(x[min(k,len(x))-1][14]/r['def']['time'] for x, r in zip(w, A)):.2f}")
