"""vb01_pre.py の結果のまとめ: スレッドごとに、VB01 のサブ MIP が上限で止まった問題と、縮約・ログの違う問題の数。前の形どうし (0・0b) の違いが揺れ。
python3 vb01_cmp.py <jsonl>"""
import json, sys
R = {(r["threads"], r["problem"], r["arm"]): r for r in map(json.loads, open(sys.argv[1]))}
for t in "14":
    Q = [p for (a, p, b) in R if a == t and b == "0"]; g = lambda p, a: R[t, p, a]
    s = [round(sum(g(p, a)["total"] or 0 for p in Q), 1) for a in ("0", "0b", "1")]
    print(f"{t}T: {len(Q)} 問、VB01 のサブ MIP が回った {sum(bool(g(p, '0')['vb']) for p in Q)}、秒の和 {s}、秒の出ない {[(p, a) for p in Q for a in ('0', '0b', '1') if g(p, a)['total'] is None]}")
    print("  上限で止まった:", {a: [(p, x) for p in Q for x in g(p, a)["vb"] if x[0] != "no"] for a in ("0", "0b", "1")})
    vb = lambda p, a: [x[:4] for x in g(p, a)["vb"]]
    print("  VB01 の結果 (状態・ノード・手間) の違う問題: 前どうし", [p for p in Q if vb(p, "0") != vb(p, "0b")], "前と後", [p for p in Q if vb(p, "0") != vb(p, "1")])
    for k in ("hash", "lines"):
        print(f"  {k} の違う問題: 前どうし", [p for p in Q if g(p, "0")[k] != g(p, "0b")[k]], "前と後", [p for p in Q if g(p, "0")[k] != g(p, "1")[k]])
