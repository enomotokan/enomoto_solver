"""「前の再スタートの成果で次の根の再スタートを判定する」形の見込みを、既存のログから数える (作らずに数えだけ):
python3 rr2prev.py <ログ.gz> ...
根の区切り = `MIP: restart N (` の行。区切りごとに、根の LP の非零 (`root LP size` の最初の行)、根の下界と暫定解
(`ROOTRESTART2 tree work` の最後の行)、区切りの終わり方 (木に入る前の再スタート = 根の再スタート / 木に入った後 = 木の再スタート / 終わり) を拾う。
根 k (k ≥ 1) が根の再スタートでできていて、根 k でも根の再スタートを通しているとき、次のどちらかなら止める (判定が変わる) と数える:
  N: 根 k の非零 ≥ 根 k−1 の非零 (前の再スタートで非零が減らなかった)
  B: 根 k の下界 − 根 k−1 の下界 < 0.01 × (根 k−1 の暫定解 − 根 k−1 の下界) (前の再スタートで下界が伸びなかった)
出力は 1 行 1 ログ: ファイル名、根の再スタートの回数、止まる最初の根の番号と理由 (なければ -)"""
import gzip, re, sys
RS = re.compile(r"^MIP: restart (\d+) \(")
NZ = re.compile(r"^MIP: root LP size: .*nonzeros (\d+)")
TW = re.compile(r"^MIP: ROOTRESTART2 tree work: .*root bound ([-0-9.eE+inf]+), incumbent ([-0-9.eE+inf]+)")
def segs(f):
    S = [dict(nnz=None, lb=None, ub=None, tree=False, end=None)]
    for x in gzip.open(f, "rt", errors="replace"):
        if RS.match(x):
            S[-1]["end"] = "tree" if S[-1]["tree"] else "root"
            S.append(dict(nnz=None, lb=None, ub=None, tree=False, end=None)); continue
        s = S[-1]
        m = NZ.match(x)
        if m and s["nnz"] is None: s["nnz"] = int(m[1])
        m = TW.match(x)
        if m and not s["tree"]: s["lb"], s["ub"] = float(m[1]), float(m[2])
        if x.startswith("TRSTAT: tree start"): s["tree"] = True
    return S
for f in sys.argv[1:]:
    S = segs(f); nroot = sum(s["end"] == "root" for s in S); hit = "-"
    for k in range(1, len(S)):
        p, c = S[k - 1], S[k]
        if p["end"] != "root" or c["end"] != "root": continue
        why = []
        if p["nnz"] and c["nnz"] and c["nnz"] >= p["nnz"]: why.append(f"N {p['nnz']}->{c['nnz']}")
        if None not in (p["lb"], c["lb"], p["ub"]) and abs(p["ub"]) < 1e300 and c["lb"] - p["lb"] < 0.01 * (p["ub"] - p["lb"]):
            why.append(f"B {p['lb']:.6g}->{c['lb']:.6g} (gap {p['ub'] - p['lb']:.4g})")
        if why: hit = f"根{k} " + ", ".join(why); break
    print(f"{f.split('/')[-1]}\t{nroot}\t{hit}")
