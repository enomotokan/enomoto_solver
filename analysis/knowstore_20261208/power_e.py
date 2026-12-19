# KNOWREAD=e の fuzz の力の確かめ: python3 power_e.py <fuzz の台本 (gen と ours を持つもの)> <問題数>。ENOMOTO_MIP_LOG=1 で回し、各問の MIP: KNOW の read_e を数える。
# 結果の分け: added>0 (探索役に組が入った) / read>0 / read 0 / no summary (前処理で解けたなど木まで行かない)
import sys, re, os, tempfile
src = open(sys.argv[1]).read().split("\nN = int(sys.argv[1])")[0]
src = src.replace("log=False", "log=True").replace("txt = f.read()", "txt = f.read(); LAST.append(txt)")
LAST = []
g = {"__name__": "pw", "LAST": LAST}; exec(compile(src, sys.argv[1], "exec"), g)
import collections
cnt = collections.Counter(); tot = [0, 0]
for seed in range(int(sys.argv[2])):
    lp = g["gen"](seed)
    g["ours"](lp); txt = LAST[-1]
    m = re.findall(r'"read_e": \[(\d+), (\d+)\]', txt)
    if not m:
        cnt["no summary"] += 1
        if cnt["no summary"] <= 2: print("TXT", len(txt), [l for l in txt.splitlines() if "KNOW" in l or "solve returned" in l or "presolve" in l][:6])
        continue
    a, b = map(int, m[-1]); tot[0] += a; tot[1] += b
    cnt["added>0" if b > 0 else ("read>0" if a > 0 else "read 0")] += 1
print(dict(cnt), "read", tot[0], "added", tot[1])
