"""sweep_pre: logs/swpre_*.log.gz の DYNPRE の行を値ごとにまとめる。python3 sweep_pre_ana.py [-v 値の名前]
列: 側 (m 主・s サブ MIP)、値、判定した問題の数、判定の回数、当たった回の割合と問題の数、半分・2 倍なら変わる回の割合と問題の数、外すと変わる問題の数。"""
import ast, collections, glob, gzip, re, sys
from pathlib import Path
import os
TAG = os.environ.get("TAG", "swpre2")  # 計測の札 (1 回目は swpre)
D = Path(__file__).resolve().parent
T = collections.defaultdict(dict); P = []
for f in sorted(glob.glob(str(D / f"logs/{TAG}_*_s1_ours.log.gz"))):
    p = re.search(TAG + r"_(.*)_s1_ours", f).group(1); P.append(p)
    for l in gzip.open(f, "rt", errors="replace"):
        if l.startswith("DYNPRE {"):
            for k, v in ast.literal_eval(l[7:]).items():
                T[k][p] = [a + b for a, b in zip(T[k].get(p, [0] * 5), v)]
names = re.findall(r"\b[A-Z][A-Z0-9_]+\b", re.sub(r"//.*", "", (D.parents[1] / "src/mip/dyncount_pre.rs").read_text().split("keys! {\n")[1].split("}")[0]))
if len(sys.argv) > 2:
    for k in ("m:", "s:"):
        for p, v in sorted(T.get(k + sys.argv[2], {}).items()): print(k + sys.argv[2], p, v)
    sys.exit()
print(f"{len(P)} 問")
print("| 側 | 値 | 問題 | 判定 | 当たり | 半分で変わる | 2 倍で変わる | 外すと変わる |\n|---|---|--:|--:|--:|--:|--:|--:|")
for n in names:
    if not any(s + n in T for s in ("m:", "s:")): print(f"| - | {n} | 0 | 0 | | | | |")
    for s in ("m", "s"):
        t = T.get(f"{s}:{n}")
        if t:
            tot = [sum(v[i] for v in t.values()) for i in range(5)]
            c = [f"{100 * tot[i] / tot[0]:.2g}% ({sum(v[i] > 0 for v in t.values())} 問)" for i in range(1, 5)]
            print(f"| {'主' if s == 'm' else 'サブ'} | {n} | {len(t)} | {tot[0]} | " + " | ".join(c) + " |")
