"""PROPROW あり (既定) となし の根の LP を並べる: python3 scantab.py <scan.jsonl> <LP の置き場>。
消した行 = クリークの拡張の段と ROWDOM が消した行の和 (ログから)。反復の比は なし / あり (当方 と HiGHS 種 0・1 の幾何平均)。"""
import json, math, re, sys
R = {}
for l in open(sys.argv[1]): r = json.loads(l); R[r["lp"], r["arm"]] = r
def log(f):
    t = open(f, errors="replace").read(); i = lambda p: sum(map(int, re.findall(p, t)))
    m = re.search(r'"m":(\d+),"nnz":(\d+)', t); return i(r"\d+ duplicate and (\d+) dominated rows removed") + i(r"\((\d+) rows dropped"), i(r"PROPROW s: \(a\) rewrote (\d+)"), i(r"extended, (\d+) nonzeros added"), m and int(m[1]), m and int(m[2]), "ROWDOM: stopped" in t
import os
fin = lambda r: r and str(r.get("status")).lower() == "optimal"
S = sys.argv[2]; L = []
print("| 問題 | 書き換えた行 | 消した行 あり→なし | 拡張の非零 あり→なし | 行 あり→なし | 非零 あり→なし | 当方の反復 あり→なし | HiGHS の反復 あり→なし | LP の値 あり→なし |"); print("|---|" + "---:|" * 8)
for p in sorted({k[0].split("@")[0] for k in R}):
    a = log(os.path.join(os.path.dirname(S.rstrip("/")), "lp", p + "_dump.log")); b = log(f"{S}/{p}@noproprow_dump.log")
    f = lambda t, h: R.get((f"{p}@{t}", h)); o = [f(t, "d:def") for t in ("def", "noproprow")]; H = [[f(t, h) for h in ("H:s0", "H:s1")] for t in ("def", "noproprow")]
    sh = lambda r: str(r["iters"]) if fin(r) else "時間切れ"; g = lambda x: math.exp(sum(math.log(max(1, r["iters"])) for r in x) / len(x)) if all(map(fin, x)) else None
    hg = [g(x) for x in H]; obj = [next((r["obj"] for r in (o[i], *H[i]) if fin(r)), None) for i in (0, 1)]
    if all(map(fin, o)): L.append(("当方", o[1]["iters"] / max(1, o[0]["iters"])))
    if all(hg): L.append(("HiGHS", hg[1] / hg[0]))
    print(f"| {p} | {a[1]} | {a[0]}→{b[0]} | {a[2]}→{b[2]} | {a[3]}→{b[3]} | {a[4]}→{b[4]} | {sh(o[0])}→{sh(o[1])} | {'→'.join('%d' % x if x else '時間切れ' for x in hg)} | {'→'.join('%.6g' % x if x is not None else '-' for x in obj)} |")
for k in ("当方", "HiGHS"):
    x = [math.log(v) for n, v in L if n == k]; print(f"\n{k} の反復の比 なし / あり: 幾何平均 {math.exp(sum(x)/len(x)):.3f} ({len(x)} 問)")
