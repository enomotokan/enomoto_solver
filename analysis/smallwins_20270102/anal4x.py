"""anal4.py と同じ引数。特定の問題を除いたときの手の効きと束の見積もりを並べる。"""
from anal4 import *
S = {"全65問": [], "−train": ["traininstance6"], "−上限際3": ["mas74", "glass4", "fiball"], "−両方": ["traininstance6", "mas74", "glass4", "fiball"]}
print("== 除いた表"); print("手 ", *S)
for a in L + ["全部"] if isinstance(L, list) else list(L) + ["全部"]:
    print(a, *(f"{math.exp(m([(sum(eff(p, b) for b in L) if a == '全部' else eff(p, a)) for p in P if p not in x])):.4f}" for x in S.values()))
