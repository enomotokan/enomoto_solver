#!/usr/bin/env python3
"""木の比べ (res_bnb_*.jsonl) の表。詰めた = (下界 − 根の LP) / (最適値 − 根の LP)"""
import json, glob
for f in sorted(glob.glob('res_bnb_*.jsonl')):
    for l in open(f):
        d = json.loads(l); at = lambda t: next((f"{v:.5g}" for s, _, v in reversed(d["trace"]) if s <= t), "-")
        print(f'{f[8:-6]:9s} {d["how"]:4s} LP {d["lp"]:.6g} 最適 {d["opt"]:.6g} 下界 {d["bound"]:.6g} 詰めた {d["closed"]:.3f} 終 {d["done"]} ノード {d["nodes"]} 秒 {d["secs"]:.0f} 壁 {d["wall"]:.0f} 式 {d["cuts"]} | 20/50/100 秒', at(20), at(50), at(100))
