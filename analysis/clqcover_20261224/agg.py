"""count_n.jsonl の集計"""
import json, sys
R = [json.loads(l) for l in open(sys.argv[1] if len(sys.argv) > 1 else "count_n.jsonl")]
for nm, S in (("重い30", [r for r in R if r["heavy"]]), ("P58", [r for r in R if r["p58"]])):
    c = [[sum(x[i] for x in r["cov"]) for i in range(8)] for r in S]; T = [sum(x[i] for x in c) for i in range(8)]
    print(f"{nm}: {len(S)} 問、拡張のログあり {sum(bool(r['cov']) for r in S)}、前処理の秒の和 {sum(r['pre'] or 0 for r in S):.0f}、行 {T[0]} 含まれる {T[1]} ({100*T[1]/max(1,T[0]):.0f}%) 既定でも消える {T[2]}、上限の後 {T[3]} 含まれる {T[4]}、拡張 {T[5]:.1f} 秒 うち含まれる行 {T[6]:.1f}、関数全体 {T[7]:.1f}")
    print("  含まれる行がある", sum(x[1] > 0 for x in c), " 既定では残る含まれる行がある (道筋が変わりうる)", sum(x[1] > x[2] or x[4] > 0 for x in c), " 上限に着く", [r["problem"] for r in S if any(x[8] for x in r["cov"])])
print("ログなし", [r["problem"] for r in R if not r["cov"]])
for r in sorted(R, key=lambda r: -sum(x[7] for x in r["cov"])):
    if sum(x[7] for x in r["cov"]) > .2: print(r["problem"], "H" * r["heavy"] + "P" * r["p58"], r["pre"], r["cov"])
