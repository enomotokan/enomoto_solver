"""same.py の集計: python3 same_sum.py 出力.jsonl 基準 新"""
import json, sys, math
R = {(r["problem"], r["v"], r["fd"]): r for r in map(json.loads, open(sys.argv[1]))}; A, B = sys.argv[2:4]
for fd in sorted({k[2] for k in R}):
    P = [p for p, v, f in R if v == A and f == fd and (p, B, fd) in R]
    rs, same, diff, tl = [], 0, [], 0
    for p in P:
        a, b = R[p, A, fd], R[p, B, fd]
        if "err" in a or "err" in b: print("ERR", p, fd, a.get("err"), b.get("err")); continue
        rs.append((b["rss"] / a["rss"], p, a["rss"], b["rss"]))
        if "time_limit" in (a["st"], b["st"]) : tl += 1; continue
        k = lambda r: (r["st"], r["z"], r["nodes"], r["it"])
        if k(a) == k(b): same += 1
        else: diff.append((p, k(a), k(b)))
    rs.sort()
    print(f"FINALDROP={fd}: {len(P)} 組、解き切った組で一致 {same}・違い {len(diff)}、時間切れを含む組 {tl}、RSS の比の幾何平均 {math.exp(sum(math.log(r[0]) for r in rs) / len(rs)):.4f}、合計 {sum(r[3] for r in rs) / sum(r[2] for r in rs):.4f}")
    for d in diff: print("  違い", *d)
    print("  減った順", [(p, a, b) for _, p, a, b in rs[:12]]); print("  増えた順", [(p, a, b) for _, p, a, b in rs[-6:]])
