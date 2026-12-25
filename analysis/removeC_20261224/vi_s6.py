"""クリークの上限に当たる問題 (根の点数の vi が f = sigmoid(1.8 (s − 0.41)) を超える) を res_csp の記録から探す: python3 vi_s6.py"""
import collections, gzip, json, math, re
C = collections.Counter(); H = []
for r in map(json.loads, open("res_csp.jsonl")):
    p = r["problem"]; t = gzip.open(f"logs/csp_{p}_s3.log.gz", "rt").read(); m = re.findall(r"CLQSIG s (\S+) .*? vi (\S+)", t); st = r["result"]["status"]
    if not m: C["点数なし", st] += 1; continue
    s, v = map(float, m[0]); f = 1 / (1 + math.exp(-1.8 * (s - .41))); C["vi > f" if v > f else "0 < vi ≤ f" if v > 0 else "vi = 0", st] += 1
    if v > f: H.append((p, st, r["wall"], r["result"].get("nodes"), s, round(f, 2), v))
print(*C.items(), sep="\n"); print(len(H)); print(*H, sep="\n")
