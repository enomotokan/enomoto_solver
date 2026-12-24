"""手順 2 の問題選び (走らせる前に決めた規則): scan.py の行 (HiGHS 1.16.1 の前処理後の構造、P58 ∪ benchmark 240 問、MPS の gz が 4 MB 以下) から、
連続の列 20 本以上・連続と整数の混ざった行 2 割以上・行と列が 3 万以下のものを、連続の列 1 本あたりの行の平均 4 以上 (多い) と未満 (少ない) に分け、
random.Random(20261225).sample で 9 問ずつ。kakapo は別に足す。使い方: python3 pick.py scan.jsonl... > problems.json"""
import json, random, sys
R = {}
for f in sys.argv[1:]:
    for l in open(f):
        r = json.loads(l)
        if "skip" not in r: R[r["p"]] = r
E = [r for r in R.values() if r["cont"] >= 20 and r["mixrow"] >= 0.2 and max(r["n"], r["m"]) <= 30000 and r["p"] != "neos-5107597-kakapo"]
A = sorted(r["p"] for r in E if r["deg_mean"] >= 4); B = sorted(r["p"] for r in E if r["deg_mean"] < 4)
g = random.Random(20261225)
print(json.dumps(dict(scanned=len(R), eligible_many=A, eligible_few=B, many=sorted(g.sample(A, min(9, len(A)))), few=sorted(g.sample(B, min(9, len(B)))))))
