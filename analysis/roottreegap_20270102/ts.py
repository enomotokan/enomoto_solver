"""A: 公開ログ (plato.asu.edu/ftp/milp_log12、2026-10〜12 の版) の全部の行 → 時系列。python3 -I ts.py <ログの所> [当方のログの所] → ts.json
行 = [秒, 終えた節, 開いた節, 下界, 解, 印]。印: R = この行の直前に再スタート (ログに書いてあるもの。COPT・Optverse は書かないので付かない)、E = COPT の区切りの空行の後 (見出しの前の空行は数えない)。
当方のログは時計と節の数が再スタートで 0 に戻るので、足し続けて通しにする。"""
import gzip, json, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent)); from common import *
num = lambda s: None if s.strip("-") in ("", "inf", "Inf", "Large") else float(s)
def cnt(t):
    m = re.match(r"([\d.]+)([KkMm]?)$", t); return int(float(m[1]) * {"": 1, "k": 1e3, "m": 1e6}[m[2].lower()]) if m else None
def secs(t):
    m = re.match(r"([\d.]+)s$", t); return float(m[1]) if m else None
def copt(T):
    R = []; bl = False; lpst = None
    for i, l in enumerate(T):
        if not l.strip():
            bl = bool(R) and not (i + 1 < len(T) and "BestBound" in T[i + 1]); continue
        t = l[1:].split() if l[:1] in " H*" else []
        if len(t) == 8 and cnt(t[0]) is not None and secs(t[-1]) is not None: R.append([secs(t[7]), cnt(t[0]), cnt(t[1]), num(t[4]), num(t[5]), "E" if bl else "", cnt(t[3])]); bl = False
    return R
def optv(T):
    R = []
    for l in T:
        t = (l[:3].replace("*", " ").replace("H", " ") + l[3:]).split()
        if len(t) == 7 and secs(t[0]) is not None and cnt(t[1]) is not None:
            try: R.append([secs(t[0]), cnt(t[1]), cnt(t[2]), num(t[4]), num(t[5]), ""])
            except ValueError: pass
    return R
def highs(T):
    R = []; rs = False
    for l in T:
        if "restarting" in l: rs = True
        m = re.match(r"^ [A-Za-z ] *([\d.]+k?) +([\d.]+k?) +([\d.]+k?) +[\d.]+% +(\S+) +(\S+) +(\S+) .*? ([\d.]+)s$", l)
        if m:
            try: R.append([float(m[7]), cnt(m[1]), cnt(m[2]), num(m[4]), num(m[5]), "R" if rs else ""]); rs = False
            except ValueError: pass
    return R
def scip(T):
    R = []; rs = False
    for l in T:
        if "restart" in l.lower() and "|" not in l: rs = True
        f = l.split("|")
        if len(f) >= 15 and (m := re.match(r"^.? *([\d.]+)([sm]?) *$", f[0])):
            try: R.append([float(m[1]) * (60 if m[2] == "m" else 1), cnt(f[1].strip()) - 1, cnt(f[2].strip()), num(f[-4].strip()), num(f[-3].strip()), "R" if rs else ""]); rs = False
            except (ValueError, TypeError): pass
    return R
def ours(T): # T: 行 (先頭に秒が付いていれば「@秒 」)
    R = []; t0 = n0 = 0.0; lt = ln = 0.0; rs = False; stamp = T and T[0].startswith("@"); inc = None; best = -1e99; seen = False
    # TCTRACE の glb・ub は前処理後の目的の値で、定数の項が入っていない。終わりの行と JSON の値の差 (off) を、最後の再スタートの行から引く。前の再スタートの行は差が分からないので 0 とし、終わりの下界を超える値は捨てる
    fin = next((json.loads(l[l.index("{"):]) for l in reversed(T) if "{" in l[:12]), {}); tc = [re.search(r"restarts (\d+) .*glb (\S+) ub (\S+)", l) for l in T if "TCTRACE" in l]; off, last, lim = 0.0, "0", 1e99
    if fin.get("bound") is not None: lim = fin["bound"] + 1e-6 * max(1, abs(fin["bound"]))
    if fin and tc: last = tc[-1][1]; off = float(tc[-1][3]) - fin["objective"] if fin.get("objective") is not None else float(tc[-1][2]) - fin["bound"]
    for l in T:
        ts = None
        if stamp and l.startswith("@"): a, _, l = l.partition(" "); ts = float(a[1:])
        if l.startswith("MIP:   ") and "sub-MIP" in l: continue
        if m := re.match(r"MIP: SHRINK presolve end: restart (\d+), .*?incumbent (\S+),", l):
            if int(m[1]) > 0: rs = True; t0 += lt; n0 += ln; lt = ln = 0.0
            inc = num(m[2]) if m[2] not in ("none", "None") else inc
        m = re.match(r"MIP: root LP (-?[\d.e+-]+) \(.*?([\d.]+)s\)", l) or re.match(r"MIP: cut round \d+: \d+ cuts \(.*?obj (-?[\d.e+-]+) \(([\d.]+)s\)", l); q = None
        if m: q = (float(m[2]), 0, 1, float(m[1]), inc)
        elif m := re.match(r"MIP: +([\d.]+)s nodes +(\d+) open +(\d+) lb (\S+) ub (\S+)", l): q = (float(m[1]), int(m[2]), int(m[3]), num(m[4]), num(m[5])); inc = q[4] if q[4] is not None else inc
        elif m := re.match(r"TCTRACE outer (\S+) solve (\S+) restarts (\d+) nodes (\d+) open (\d+) glb (\S+) ub (\S+)", l): o = off if m[3] == last else 0.0; q = (float(m[2]), int(m[4]), int(m[5]), num(m[6]) - o, num(m[7]) and num(m[7]) - o); inc = q[4] if q[4] is not None else inc
        if stamp and l.startswith("MIP: ") and " nodes " in l: continue # 働き手 1 本の値なので使わない
        if q and q[3] is not None and abs(q[3]) < 1e50 and q[3] <= lim:
            lt, ln = max(lt, q[0]), max(ln, q[1]); best = max(best, q[3]); R.append([round(ts if ts is not None else t0 + q[0], 2), int(n0 + q[1]), q[2], best, q[4], "R" if rs else ""]); rs = False
    return R
if __name__ == "__main__":
    L = Path(sys.argv[1]); O = {}; P = set(B + C)
    for nm, fn in (("copt", copt), ("optverse", optv), ("highs", highs), ("scip", scip)):
        cur, bl = None, {}
        for l in open(next(L.glob(f"*{nm}.*.out")), errors="replace"):
            if m := re.match(r"@01 modified/p_(.+)\.mps", l): cur = m[1]; bl[cur] = []
            elif cur: bl[cur].append(l.rstrip("\n"))
        for p in P: O.setdefault(p, {})[nm] = fn(bl.get(p, []))
    for p in P: f = D / f"logs/def4_{p}.log.gz"; O[p]["ours_def"] = ours([l.rstrip("\n") for l in gzip.open(f, "rt", errors="replace")]) if f.exists() else []
    json.dump(O, open(D / "ts.json", "w")); [print(short(p), {k: (len(v), v[-1][:5] if v else None) for k, v in O[p].items()}) for p in B + C]
