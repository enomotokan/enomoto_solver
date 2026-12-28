"""1 節の表: HiGHS の深さ 1 のサブ MIP (SUBDIAG) と、当方の根のサブ MIP (SUBMIP_VERBOSE・RHSTAT) を問題ごとに並べる。
python3 tab.py <問題>...  (logs/<問題>_highs.log.gz・logs/<問題>_ours.log.gz)"""
import gzip, re, sys
B = re.compile(r"SUBDIAG begin id (\d+) depth 1 kind (\S+) t ([0-9.]+) parentlb (\S+) offset (\S+) rows (\d+) cols (\d+) int (\d+) free (\d+) rate (\S+) maxnodes (\d+) parentsols (\d+) parentrows (\d+) upper (\S+)")
E = re.compile(r"SUBDIAG end id (\d+) depth 1 kind (\S+) t ([0-9.]+) secs ([0-9.]+) status (\d+) nodes (\d+) lpiters (-?\d+) presolved (-?\d+) x (-?\d+) obj (\S+)")
S0 = re.compile(r"SUBDIAG sol depth 0 t ([0-9.]+) src \d+ \((\S+)\) obj (\S+)")
RS = re.compile(r"SUBDIAG rootsep depth 0 t ([0-9.]+) rounds (\d+) obj (\S+) -> (\S+)")


def highs(p, nmax=14):
    ls = gzip.open(f"logs/{p}_highs.log.gz", "rt", errors="replace").read().splitlines()
    out, beg = [], {}
    for l in ls:
        m = RS.search(l)
        if m: out.append(f"  根のカット {m[2]} 巡 (t {m[1]}): LP {m[3]} -> {m[4]}"); continue
        m = S0.search(l)
        if m: out.append(f"  解 t {m[1]} 出所 {m[2]} 値 {m[3]}"); continue
        m = B.search(l)
        if m: beg[m[1]] = m; continue
        m = E.search(l)
        if m and m[1] in beg:
            b = beg[m[1]]
            ok = m[10] != "inf" and float(m[10]) < float(b[14]) - 1e-9
            out.append(f"  {b[2]:4s} t {b[3]:>6s} 固定率 {float(b[10]):.2f} 自由な整数 {b[9]}/{b[8]} -> 前処理後 {m[8]}x{m[9]}  {float(m[4]):.2f}s ノード {m[6]} 状態 {m[5]} {'解あり' if ok else '-'}")
    for l in ls:
        if l.startswith("HDIAG"): out.append("  " + l)
    return out


SUB = re.compile(r"^MIP:   sub-MIP: (\d+) free columns of (\d+), status (\S+), nodes (\d+), objective (\S+), bound (\S+), ([0-9.]+)s")
RH = re.compile(r"^RHSUB\t([^\t]+)\t")
FR = re.compile(r"^MIP:   (.*fixing rate.*)")
INC = re.compile(r"^MIP: new incumbent (\S+) at node (\d+) \(([0-9.]+)s\) \[(.+)\]")
RHE = re.compile(r"^MIP: root heuristic ([^:]+): (\S+).*\(([0-9.]+)s\)")


def ours(p):
    ls = gzip.open(f"logs/{p}_ours.log.gz", "rt", errors="replace").read().splitlines()
    out, pend = [], []
    for l in ls:
        if l.startswith("TRSTAT: tree start"): out.append("  " + l[:120]); break
        m = FR.match(l)
        if m: pend.append(m[1][:110]); continue
        m = SUB.match(l)
        if m:
            out.append(f"    sub-MIP 自由 {m[1]}/{m[2]} {m[3]} ノード {m[4]} 値 {m[5]} {m[7]}s  [{'; '.join(pend)}]"); pend = []; continue
        m = INC.match(l)
        if m: out.append(f"  解 {m[3]}s {m[4]} 値 {m[1]}"); continue
        m = RHE.match(l)
        if m and (float(m[3]) >= 0.3 or m[2] != "none"): out.append(f"  根の {m[1]}: {m[2]} ({m[3]}s)")
    return out


for p in sys.argv[1:]:
    print(f"## {p}\n### HiGHS (種 0)"); print("\n".join(highs(p)))
    print("### 当方 (根、木に入るまで)"); print("\n".join(ours(p)))
