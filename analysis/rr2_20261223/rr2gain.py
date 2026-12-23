"""根の再スタート 1 回ごとの成果を並べる: python3 rr2gain.py <ログ.gz> ...
根 k−1 が根の再スタートで終わった所ごとに、非零の比 (根 k の LP の非零 ÷ 根 k−1)、下界の伸び ÷ 根 k−1 のギャップ、
固まった整数列 (restart の行の newly fixed)、持ち込んだカットの数を出す (拾い方は rr2prev.py と同じ)"""
import gzip, re, sys
RS = re.compile(r"^MIP: restart (\d+) \((\d+) of (\d+) integer columns newly fixed at the root, (\d+) cuts kept")
NZ = re.compile(r"^MIP: root LP size: .*nonzeros (\d+)")
TW = re.compile(r"^MIP: ROOTRESTART2 tree work: .*root bound ([-0-9.eE+inf]+), incumbent ([-0-9.eE+inf]+)")
for f in sys.argv[1:]:
    S = [dict(nnz=None, lb=None, ub=None, tree=False, end=None, fix=None)]
    for x in gzip.open(f, "rt", errors="replace"):
        m = RS.match(x)
        if m:
            S[-1]["end"] = "tree" if S[-1]["tree"] else "root"; S[-1]["fix"] = (int(m[2]), int(m[3]), int(m[4]))
            S.append(dict(nnz=None, lb=None, ub=None, tree=False, end=None, fix=None)); continue
        s = S[-1]; m = NZ.match(x)
        if m and s["nnz"] is None: s["nnz"] = int(m[1])
        m = TW.match(x)
        if m and not s["tree"]: s["lb"], s["ub"] = float(m[1]), float(m[2])
        if x.startswith("TRSTAT: tree start"): s["tree"] = True
    out = []
    for k in range(1, len(S)):
        p, c = S[k - 1], S[k]
        if p["end"] != "root": continue
        nz = f"{c['nnz'] / p['nnz']:.2f}" if p["nnz"] and c["nnz"] else "?"
        g = f"{(c['lb'] - p['lb']) / (p['ub'] - p['lb']):.3f}" if None not in (p["lb"], c["lb"], p["ub"]) and abs(p["ub"]) < 1e300 and p["ub"] > p["lb"] else "?"
        out.append(f"根{k}: 非零 {nz} 伸び/ギャップ {g} 固定 {p['fix'][0]}/{p['fix'][1]} カット {p['fix'][2]}")
    print(f"{f.split('/')[-1]}\t" + " | ".join(out))
