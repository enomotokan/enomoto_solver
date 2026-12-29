"""範囲の確かめの腕ごとの fuzz_smallcoef の画面の出力を、=1 と 1 行ずつ (状態・値・下界、秒とノード数を除く) 比べる: python3 fuzz8.py <ログの置き場>"""
import re, sys
S = sys.argv[1] + "/"
for g, n0 in (("sc", 0), ("sd", 10000)):
    A = {}
    for m in ("1f1", "7f1", "8f0", "8f1"):
        t = open(f"{S}{g}_{m}.log").read(); e = open(f"{S}{g}_{m}.err").read(); A[m] = [re.sub(r" \([\d.]+s\)|, nodes \d+", "", l) for l in t.split("\n") if l.startswith("Result:")]
        print(f"種 {n0}〜 腕 {m}: {len(A[m])} 問、反転 {e.count('RANGE8 flip')}、戻した {e.count('RANGE8: ')}、主単体 {e.count('RANGE8 primal')} (失敗 {len(re.findall(r'RANGE8 primal(?!.*Some.Optimal)', e))})、panic {e.count('panicked')}、BAD {len(re.findall('^BAD', t, re.M))}、=1 との違い {[(n0 + i, a[8:60], b[8:60]) for i, (a, b) in enumerate(zip(A['1f1'], A[m])) if a != b]}")
