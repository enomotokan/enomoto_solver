"""path_0.jsonl と path_1.jsonl (試作 切・入) の、前処理の縮約とログの指紋の違い。python3 pathcmp.py"""
import json
a, b, n = [{(r := json.loads(l))["problem"]: r for l in open(f)} for f in ("path_0.jsonl", "path_1.jsonl", "count_n.jsonl")]
D = [p for p in a if a[p]["lines"] != b[p]["lines"] or a[p]["hash"] != b[p]["hash"]]
print(len(a), "問、違う", len(D), "うち P58", sum(a[p]["p58"] for p in D)); print("切と =n でも違う (揺れ)", [p for p in a if a[p]["lines"] != n[p]["lines"]])
for p in D: print(p, "H" * a[p]["heavy"] + "P" * a[p]["p58"], "縮約同じ", a[p]["hash"] == b[p]["hash"], "前処理の秒", a[p]["pre"], b[p]["pre"], "拡張 [行, 足した非零, 消えた行, 秒]", a[p]["ext"], b[p]["ext"])
