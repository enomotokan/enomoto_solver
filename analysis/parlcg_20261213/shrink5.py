#!/usr/bin/env python3
"""plan5 (res5_p58l.jsonl) の `MIP: SHRINK` 行を表にする (7 節の続き)。
段: 前処理の終わり・根の LP の終わり (どちらも最初の求解 restart 0)、根の終わり (最初に出た行。木の始め)。
最良 = 4 つの形の最終値と途中の暫定解の最小。差 = (暫定解 − 最良) / max(|最良|, 1)、暫定解なしは "-"。"""
import json, re, sys
from collections import defaultdict
f = sys.argv[1] if len(sys.argv) > 1 else "res5_p58l.jsonl"
R = defaultdict(dict)
for l in open(f):
    x = json.loads(l); R[x["problem"]][x["tag"]] = x
rx = re.compile(r"SHRINK (presolve end|root LP end|root end): restart (\d+), t ([\d.]+)s, incumbent (\S+), fixed integer columns (\d+), free columns (\d+) of (\d+), root reduced-cost fixings (\d+)")
def parse(x):
    st = {}
    for k in x["keep"]:
        m = rx.search(k)
        if not m: continue
        s, r = m.group(1), int(m.group(2))
        if s != "root end" and r != 0: continue
        if s in st: continue
        z = None if m.group(4) == "none" else float(m.group(4))
        st[s] = dict(r=r, z=z, fix=int(m.group(5)), free=int(m.group(6)), n=int(m.group(7)), rc=int(m.group(8)))
    return st
arms = ["d5", "h5", "u5", "v5"]
S = {p: {a: parse(v[a]) for a in arms if a in v} for p, v in R.items()}
def best(p):
    b = []
    for a, x in R[p].items():
        o = x["result"].get("objective")
        if o is not None and x["result"].get("status") in ("optimal", "time_limit"): b.append(o)
        for s in S[p].get(a, {}).values():
            if s["z"] is not None: b.append(s["z"])
    return min(b) if b else None
def gap(z, b):
    if z is None or b is None: return "-"
    return f"{(z - b) / max(abs(b), 1):.3g}"
stages = ["presolve end", "root LP end", "root end"]
print("| 問題 | 形 | " + " | ".join(f"{s} 差" for s in stages) + " | 根の終わり rc 固定 | 根の終わり 自由な列 / n | 結果 秒 |")
print("|---" * 8 + "|")
better = []
for p in sorted(S):
    b = best(p)
    for a in arms:
        st = S[p].get(a)
        if st is None: continue
        re_ = st.get("root end")
        res = R[p][a]["result"]
        print(f"| {p} | {a} | " + " | ".join(gap(st[s]["z"], b) if s in st else "(なし)" for s in stages)
              + f" | {re_['rc'] if re_ else '-'} | {(str(re_['free']) + ' / ' + str(re_['n'])) if re_ else '-'} | {res.get('status','?')[:3]} {res.get('time',0):.1f} |")
    d = S[p].get("d5", {})
    for a in arms[1:]:
        st = S[p].get(a, {})
        if "root end" not in st or "root end" not in d: continue
        early = any(s in st and s in d and st[s]["z"] is not None and (d[s]["z"] is None or st[s]["z"] < d[s]["z"] - 1e-9) for s in stages[:2])
        if early and st["root end"]["free"] < d["root end"]["free"]:
            better.append((p, a, d["root end"]["free"], st["root end"]["free"], d["root end"]["rc"], st["root end"]["rc"], R[p]["d5"]["result"].get("time"), R[p][a]["result"].get("time")))
print()
print("早い暫定解で既定より縮んだ問題 (前処理の終わりか根の LP の終わりの暫定解が既定より良く、根の終わりの自由な列が既定より少ない):")
for x in better:
    print(f"- {x[0]} {x[1]}: 自由な列 {x[2]} → {x[3]}、rc 固定 {x[4]} → {x[5]}、秒 {x[6]:.1f} → {x[7]:.1f}")
