"""計装した HiGHS のログ (HP 行) から ENOMOTO_MIP_BRANCH_REPLAY のファイルを作る: python3 hp2replay.py <ログ> > replay.txt
tree_replay_20261022/highs_to_replay.py との違い:
- 分枝した列を HB 行でなく、先に評価した子の道筋から決める (HB の出ない分枝が半分近くある)。
- HiGHS は待ち行列から取り出すとき、大域で効かなくなった分枝を道筋から落とす (HighsDomain::setDomainChangeStack)。落とす前の道筋に戻す:
  まだ評価していない兄弟のうち、落とした後の道筋を順序どおりに含む最短のもの (同じ長さなら後にできたもの) とみなす。
- 同じ列・同じ向きの繰り返しは 1 つにまとめる。"""
import re, sys
N = {}; up = {}; alias = {(): ()}; pend = {}; lost = 0; fixed = 0
def sub(a, b):
    it = iter(b); return all(x in it for x in a)
def key(p): return tuple(dict.fromkeys(re.match(r"\d+[ud]", x).group() for x in p))
for l in open(sys.argv[1]):
    if not l.startswith("HP "): continue
    t = l.split(); seq, d, r, lp, lb, rows, inbr, nfix, rs = t[1:10]
    p = tuple(re.match(r"\d+[ud]", x).group() for x in t[10:] if x[0] != "#"); why = [x for x in t[10:] if x[0] == "#"]
    if p not in alias and p[:-1] in alias: alias[p] = alias[p[:-1]] + (p[-1],)
    elif p not in alias:
        c = [q for q in pend if q and q[-1] == p[-1] and sub(p, q)] or [q for q in pend if sub(p, q)]
        if c: alias[p] = min(c, key=lambda q: (len(q), -pend[q])); fixed += 1
        else: alias[p] = p; lost += 1
    f = alias[p]; pend.pop(f, None); k = frozenset(f)
    if k in N: N[k].update(r=r, lp=lp, nfix=nfix, why=why)
    else:
        N[k] = dict(seq=len(N), r=r, lp=lp, nfix=nfix, d=d, p=key(f), why=why)
        if f:
            c, u = f[-1][:-1], f[-1][-1]; up.setdefault(frozenset(f[:-1]), (c, u)); s = f[:-1] + (c + "ud"[u == "u"],)
            if frozenset(s) not in N: pend[s] = len(N)
print("道筋を戻した", fixed, "戻せない", lost, "片方の子を評価していない分枝", len(pend), file=sys.stderr)
for k, n in N.items():
    c = up.get(k, ("-1", "d")) if n["r"] == "5" else ("-1", "d")
    print(n["seq"], n["r"], c[0], int(c[1] == "u"), n["lp"], n["nfix"], n["d"], *[x + "0" for x in n["p"]], *n["why"])
