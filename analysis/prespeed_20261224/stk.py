"""perf script (-F ip,sym) の呼び出しの鎖の集計。python3 stk.py <置き場> [問題,...|-] [伝播の呼び手の深さ]
問題ごとの秒 (99 Hz の標本 / 99) で足し合わせ、関数ごとの込み・自前の秒と、伝播 (Domain::propagate*) の一番近い外の呼び手ごとの秒を出す"""
import gzip, re, sys
from collections import Counter
from pathlib import Path
D = Path(sys.argv[1]); P = [] if len(sys.argv) < 3 or sys.argv[2] == "-" else sys.argv[2].split(",")
def short(s):
    # v0 マングルの名から識別子をつなぐ
    if not s.startswith("_R"): return s[:60]
    out, i = [], 0
    for m in re.finditer(r"(?<![0-9A-Za-z_])?(\d+)_?([A-Za-z_].*)", s[2:]): break
    t = s.split(".llvm")[0]; k = 2
    while k < len(t):
        m = re.compile(r"(\d+)_?").match(t, k)
        if m and 0 < int(m[1]) < 80 and k + len(m[0]) + int(m[1]) <= len(t) and re.match(r"[A-Za-z_]", t[m.end():m.end() + 1]):
            w = t[m.end():m.end() + int(m[1])]
            if re.fullmatch(r"\w+", w): out.append(w); k = m.end() + int(m[1]); continue
        k += 1
    out = [w for w in out if w not in ("_core", "core", "alloc", "mip", "std")]
    return "::".join(out[:4]) or s[:60]
inc, slf, call, tot = Counter(), Counter(), Counter(), Counter(); memo = {}; hot = {}
for f in sorted(D.glob("*.stk.gz")):
    p = f.name[:-7]
    if P and p not in P: continue
    ci = Counter()
    for b in gzip.open(f, "rt", errors="replace").read().split("\n\n"):
        fr = []
        for l in b.splitlines():
            q = l.split(None, 1)
            if len(q) == 2:
                s = q[1]
                if s not in memo: memo[s] = short(s)
                fr.append(memo[s])
        if not fr or not any("parse" not in x for x in fr) or any("parse_mps" in x for x in fr): continue
        tot[p] += 1; slf[fr[0]] += 1
        for x in set(fr): inc[x] += 1; ci[x] += 1
        if any("Domain::propagate" in x for x in fr):
            k = max(i for i, x in enumerate(fr) if "Domain::propagate" in x)
            call[next((x for x in fr[k + 1:] if "Domain" not in x), "?")] += 1
    hot[p] = ci
T = sum(tot.values()); print("標本の秒", round(T / 99, 1), "問題", len(tot))
print("--- 込み"); [print(f"{v / 99:8.1f} {100 * v / T:5.1f}% {k:70s} " + " ".join(f"{p}:{c[k] / tot[p]:.0%}" for p, c in sorted(hot.items(), key=lambda t: -t[1][k] / tot[t[0]])[:3])) for k, v in inc.most_common(90)]
print("--- 自前"); [print(f"{v / 99:8.1f} {100 * v / T:5.1f}% {k}") for k, v in slf.most_common(45)]
print("--- 伝播の外の呼び手"); [print(f"{v / 99:8.1f} {100 * v / T:5.1f}% {k}") for k, v in call.most_common(20)]
