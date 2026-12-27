"""クリークの拡張の後の短い行のうち、元の長い行 (PROPROW も拡張もない LP) に含まれるままの行と、はみ出した行を数える: python3 -I extcover.py 元.mps 拡張の前.mps 拡張の後.mps"""
import collections, os, sys
exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "coverwhy.py")).read().split("O, F =")[0])
pk = lambda x: x[1] in "LE" and all(abs(v) == 1 for _, v in x[0]) and x[2] + sum(v < 0 for _, v in x[0]) == 1
O, F, G = map(load, sys.argv[1:4]); L = [frozenset(x[0]) for x in O if pk(x)]; by = collections.defaultdict(list)
for i, s in enumerate(L):
    for c in s: by[c].append(i)
def inside(s): return any(len(L[k]) > len(s) and s <= L[k] for k in min((by.get(c, []) for c in s), key=len))
f = [frozenset(x[0]) for x in F if x[1] == "L" and pk(x)]; g = [frozenset(x[0]) for x in G if x[1] == "L" and pk(x)]; sf = set(f)
print("拡張の前の集合詰め", len(f), "長い行に含まれる", sum(map(inside, f)))
new = [s for s in g if s not in sf]; print("拡張の後", len(g), "拡張で変わった", len(new), "それでも含まれる", sum(map(inside, new)), "変わらず含まれる", sum(inside(s) for s in g if s in sf))
