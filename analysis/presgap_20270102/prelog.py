"""公開ログ (plato.asu.edu/ftp/milp_log12) の前処理の部分を写し取る: python3 -I prelog.py <ログの所> [問題 ...] → 標準出力に表。
COPT は元・前処理の後の行 × 列・非零・種類、係数と費用の範囲、根の始めの下界と分数の数・秒。Optverse・HiGHS も同じ範囲。クリークの表の大きさは 3 者ともログに無い。"""
import re, sys
from pathlib import Path
L = Path(sys.argv[1]); P = sys.argv[2:]
def sect(f):
    D = {}; c = None
    for l in open(L / f"modified.{f}.12threads.7200s.out", errors="replace"):
        m = re.match(r"@01 modified/p_(.*)\.mps\.gz", l)
        if m: c = D[m[1]] = []
        if c is not None: c.append(l.rstrip())
    return D
C, O, H = sect("copt"), sect("optverse"), sect("highs")
def after(T, key, n): i = next((i for i, l in enumerate(T) if l.startswith(key)), None); return [x.strip() for x in T[i + 1:i + 1 + n]] if i is not None else []
for p in P or sorted(C):
    print("##", p); T = C[p]
    print("- COPT 元:", "; ".join(after(T, "The original problem has", 2)))
    a = after(T, "The presolved problem has", 3); print("- COPT 後:", "; ".join(x for x in a if x))
    print("- COPT 範囲:", "; ".join(re.sub(r" +", " ", x) for x in after(T, "Problem info", 5) if x))
    i = next((i for i, l in enumerate(T) if "BestBound" in l), None); q = None; out = []
    for l in T[i + 1:i + 60] if i else []:
        t = l.replace("H ", "  ", 1).replace("*", " ").split()
        if len(t) == 8 and t[0] == "0" and (t[3], t[4]) != q: q = (t[3], t[4]); out.append(f"{t[7]} {t[4]} (分数 {t[3]})")
    print("- COPT 根の下界の動き:", " → ".join(out[:14]))
    T = O.get(p, []); print("- Optverse 後:", "; ".join(after(T, "After presolve", 1)), "|", next((l for l in T if l.startswith("Presolve time")), ""))
    b = []
    for l in T:
        t = l.replace("H", " ").replace("*", " ").split()
        if len(t) == 7 and t[0].endswith("s") and t[1] == "0" and (not b or b[-1].split()[1] != t[4]): b.append(f"{t[0]} {t[4]}")
    print("- Optverse 根の下界の動き:", " → ".join(b[:10]))
    T = H.get(p, []); i = next((i for i, l in enumerate(T) if l.startswith("Presolving model")), None)
    if i: print("- HiGHS 段:", " → ".join(l for l in T[i + 1:i + 14] if re.match(r"\d+ rows,", l)))
    print("- HiGHS 後:", "; ".join(after(T, "Solving MIP model with", 3)))
    b = [l.split() for l in T if re.match(r"^ [A-Za-z ] +0 +0 +0 ", l)]
    print("- HiGHS 根の下界:", " → ".join(dict.fromkeys(x[-9 if x[0].isdigit() else -9] for x in b[:9])) if b else "")
