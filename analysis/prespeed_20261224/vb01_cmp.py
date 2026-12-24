"""vb01_pre.py の結果のまとめ: スレッドごとに、VB01 のサブ MIP が上限で止まった問題と、縮約・ログの違う問題。python3 vb01_cmp.py <jsonl>"""
import json, sys
R = {(r["threads"], r["problem"], r["arm"]): r for r in map(json.loads, open(sys.argv[1]))}
st = lambda r: [(x[0], x[2], f"{x[3]:.2e}", x[4]) for x in r["vb"] if x[0] != "no"]
for t in "14":
    Q = [p for (a, p, b) in R if a == t and b == "0" and (t, p, "1") in R]
    s = lambda a: round(sum(R[t, p, a]["total"] or 0 for p in Q), 1)
    print(f"{t}T: {len(Q)} 問、VB01 のサブ MIP が回った {sum(bool(R[t, p, '0']['vb']) for p in Q)}、前処理の秒の和 前 {s('0')} 後 {s('1')}、秒の出ない問題 {[p for p in Q if R[t, p, '0']['total'] is None]}")
    for p in Q:
        a, b = R[t, p, "0"], R[t, p, "1"]
        if a["hash"] != b["hash"] or a["lines"] != b["lines"] or st(a) or st(b):
            print("  ", p, "縮約同じ" if a["hash"] == b["hash"] else "縮約違う", "ログ同じ" if a["lines"] == b["lines"] else "ログ違う", a["total"], b["total"], "前", st(a), "後", st(b))
