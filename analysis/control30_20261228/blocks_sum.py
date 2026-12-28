"""blocks.jsonl の表: python3 blocks_sum.py。塊ごとの非零の増減 (なしとの差) で、増えない = 採る"""
import json
from collections import defaultdict
from pathlib import Path
Z, G, B = {}, {}, defaultdict(list)
for l in open(Path(__file__).with_name("blocks.jsonl")):
    r = json.loads(l); (B[r["p"]].append(r) if r["b"] >= 0 else (Z if r["h"] == "0" else G).__setitem__(r["p"], r))
print("| 問題 | 塊 | 見た塊 | 採る (減る / 同じ) | 捨てる | 行 なし → 全部 | 非零 なし → 全部 | 塊の差の和 |\n|---|---|---|---|---|---|---|---|")
for p, z in Z.items():
    g = G[p]; bs = B[p] or [g]; d = [b["nnz"] - z["nnz"] for b in bs if "nnz" in b]
    print(f"| {p} | {g.get('blocks')} | {len(bs)} | {sum(x < 0 for x in d)} / {sum(x == 0 for x in d)} | {sum(x > 0 for x in d)} | {z.get('rows')} → {g.get('rows')} | {z.get('nnz')} → {g.get('nnz')} | {sum(d)} |")
