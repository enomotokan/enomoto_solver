#!/usr/bin/env python3
"""res_chain.jsonl を (問題, T, 種) ごとに、基準と鎖を足し上げた行を足した模型で並べる。"""
import json, os
D = os.path.dirname(os.path.abspath(__file__))
R = {}
for l in open(os.path.join(D, "res_chain.jsonl")):
    r = json.loads(l); p = r["problem"]; a = p.endswith("chain")
    R.setdefault((p[:-5] if a else p, r["threads"], r["seed"]), {})[a] = r["result"]
f = lambda v: "-" if v is None else f"{v:.7g}"
print("問題 T 種 | 基準: 状態 秒 ノード 下界 値 | 足した模型: 同じ")
for k in sorted(R):
    s = []
    for a in (False, True):
        r = R[k].get(a)
        s.append("(未)" if r is None else f'{r["status"]} {r["time"]:.1f} {r["nodes"]} {f(r["bound"])} {f(r["objective"])}')
    print(*k, "|", s[0], "|", s[1])
