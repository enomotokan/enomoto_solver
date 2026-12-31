"""公開ログ (plato.asu.edu/ftp/milp_log12) から、根の始め・根の終わりの下界と、その時の暫定解・時刻・ノード数を拾う: python3 -I publog.py <ログの所> → publog.json
対象は groups.json の A・B の候補すべてと、全 240 問の COPT・HiGHS・Optverse。問題は SCIP の軽い前処理と並べ替えを通した版 (p_*) なので、大きさは MIPLIB の元と違う。
根の始め = ノード 0 の行の最初の有限な下界 (COPT は IntInf > 0 の行)、根の終わり = ノード 0 (処理済み 0) の最後の行。COPT・Optverse のログは、カットと根の中の書き換え・再スタートを区別しない。"""
import json, re, sys
from pathlib import Path
L = Path(sys.argv[1]); D = Path(__file__).resolve().parent
num = lambda s: None if s in ("--", "inf", "-inf", "Inf", "-Inf") else float(s)
def cnt(t):
    m = re.match(r"([\d.]+)([KkMm]?)$", t); return int(float(m[1]) * {"": 1, "k": 1e3, "m": 1e6}[m[2].lower()]) if m else None
def secs(t):
    m = re.match(r"([\d.]+)s$", t); return float(m[1]) if m else None
def copt(T):
    R = []
    for l in T:
        t = l.replace("H ", "  ", 1).replace("*", " ").split() if l[:1] in " H*" else []
        if len(t) == 8 and cnt(t[0]) is not None and cnt(t[1]) is not None and secs(t[-1]) is not None: R.append((cnt(t[0]), cnt(t[3]), num(t[4]), num(t[5]), secs(t[7])))
    pre = next((T[i + 1].strip() for i, l in enumerate(T) if l.startswith("The presolved problem has")), None)
    lp = next((r for r in R if r[0] == 0 and r[1] and r[2] is not None), None); root = [r for r in R if r[0] == 0 and r[2] is not None]
    return R, pre, lp, root[-1] if root else None
def optv(T):
    R = []
    for l in T:
        t = l.replace("*", " ").replace("H", " ").split()
        if len(t) == 7 and t[0].endswith("s") and cnt(t[1]) is not None and secs(t[0]) is not None:
            try: R.append((cnt(t[1]), 1, num(t[4]), num(t[5]), secs(t[0])))
            except ValueError: pass
    pre = next((T[i + 1].strip() for i, l in enumerate(T) if l.startswith("After presolve")), None); root = [r for r in R if r[0] == 0 and r[2] is not None]
    return R, pre, root[0] if root else None, root[-1] if root else None
def highs(T):
    R = []
    for l in T:
        m = re.match(r"^ [A-Za-z ] *([\d.]+k?) +(\d+k?) +(\d+k?) +[\d.]+% +(\S+) +(\S+) +(\S+) .*? ([\d.]+)s$", l)
        if m:
            try: R.append((int(float(m[1].replace("k", "e3"))), int(m[7] is not None), num(m[4]), num(m[5]), float(m[7]), l.split()[-2]))
            except ValueError: pass
    i = next((i for i, l in enumerate(T) if l.startswith("Solving MIP model with")), None); pre = " ".join(x.strip() for x in T[i + 1:i + 3]) if i else None
    root = [r for r in R if r[0] == 0 and r[2] is not None]; lp = next((r for r in root if r[5] != "0"), None)
    return R, pre, lp, root[-1] if root else None
O = {}
for nm, fn in (("copt", copt), ("highs", highs), ("optverse", optv)):
    cur, B = None, {}
    for l in open(L / f"{dict(copt='copt', highs='highs', optverse='optv')[nm]}.txt", errors="replace"):
        l = l.rstrip("\n"); m = re.match(r"@01 modified/p_(.+)\.mps", l)
        if m: cur = m[1]; B[cur] = []
        elif cur: B[cur].append(l)
    for p, T in B.items():
        R, pre, lp, root = fn(T); f = lambda r: r and dict(bound=r[2], inc=r[3], t=r[4])
        O.setdefault(p, {})[nm] = dict(pre=pre, lp=f(lp), root=f(root), nodes=max((r[0] for r in R), default=None), last=f(R[-1]) if R else None, restarts=sum("estart" in l for l in T))
json.dump(O, open(D / "publog.json", "w"), indent=0); print(len(O), {n: sum(1 for v in O.values() if v.get(n, {}).get("lp")) for n in ("copt", "highs", "optverse")})
