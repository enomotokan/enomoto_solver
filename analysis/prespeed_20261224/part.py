"""呼び出しの鎖を、親の関数の直下の呼び先で重なりなく分ける。python3 part.py <置き場> <親の名の一部> [問題,...|-] [件数]
親は一番内側の出現で切る (入れ子の前処理を二重に数えない)。問題ごとの上位 3 つの割合も出す"""
import gzip, re, sys
from collections import Counter, defaultdict
from pathlib import Path
D, PAR = Path(sys.argv[1]), sys.argv[2]
P = [] if len(sys.argv) < 4 or sys.argv[3] == "-" else sys.argv[3].split(",")
N = int(sys.argv[4]) if len(sys.argv) > 4 else 40
def names(s):
    s = s.split(".llvm")[0]; out, k = [], 2
    if not s.startswith("_R"): return s[:50]
    while k < len(s):
        m = re.compile(r"(\d+)_?").match(s, k)
        if m and 0 < int(m[1]) < 80 and re.fullmatch(r"[A-Za-z_]\w*", s[m.end():m.end() + int(m[1])] or "-") and len(s[m.end():m.end() + int(m[1])]) == int(m[1]):
            out.append(s[m.end():m.end() + int(m[1])]); k = m.end() + int(m[1])
        else: k += 1
    return "::".join([w for w in out if w not in ("_core", "core", "alloc", "mip", "std")][:4]) or s[:50]
memo, tot, by = {}, Counter(), defaultdict(Counter)
for f in sorted(D.glob("*.stk.gz")):
    p = f.name[:-7]
    if P and p not in P: continue
    for b in gzip.open(f, "rt", errors="replace").read().split("\n\n"):
        fr = [memo.setdefault(q[1], names(q[1])) for q in (l.split(None, 1) for l in b.splitlines()) if len(q) == 2]
        if not fr or any("parse_mps" in x for x in fr): continue
        tot[p] += 1
        i = next((i for i, x in enumerate(fr) if re.search(PAR + r"$", x)), None)
        if i is not None: by["(自前)" if i == 0 else fr[i - 1]][p] += 1
A = sum(sum(c.values()) for c in by.values()); print(f"親 {PAR}: {A / 99:.1f} 秒 / 全体 {sum(tot.values()) / 99:.1f} 秒")
for k, c in sorted(by.items(), key=lambda t: -sum(t[1].values()))[:N]:
    print(f"{sum(c.values()) / 99:8.1f} {100 * sum(c.values()) / A:5.1f}% {k[:62]:62s} " + " ".join(f"{p}:{v / 99:.0f}s" for p, v in c.most_common(4)))
