"""dry.py の結果の表: python3 ana_dry.py 結果.jsonl ... → 規則ごとの発動 (本体 + 仕上げ) の延べ数と問題数、問題ごとの一覧"""
import json, sys
NAME = ["手間 2", "進み 3", "両方 4", "進み+原因 5", "原因 1 回 6"]
IDX = [(2, 5), (3, 6), (4, 7), (10, 11), (12, 13)]
for f in sys.argv[1:]:
    R = [r for r in map(json.loads, open(f)) if r["fired"]]
    v = lambda r: [r["fired"][a] + r["fired"][b] for a, b in IDX]
    print(f"== {f} {len(R)} 問、照合落ち {sum(r['pd'][0] + 0 for r in R)}+仕上げ {sum(r['pd'][1] for r in R)}、うち原因が飛ばした行 {sum(r['fired'][8] for r in R)}+{sum(r['fired'][9] for r in R)}")
    for k, n in enumerate(NAME): print(f"  {n}: 延べ {sum(v(r)[k] for r in R)}、{sum(v(r)[k] > 0 for r in R)} 問")
    print("  問題 状態 [2,3,4,5,6] 照合落ち(本体,仕上げ) 原因が飛ばした行(本体,仕上げ) 双対の反復")
    for r in R:
        if any(v(r)) or r["fired"][8]: print("   ", r["problem"], r["status"], v(r), r["pd"][:2], r["fired"][8:10], r["it"][0])
