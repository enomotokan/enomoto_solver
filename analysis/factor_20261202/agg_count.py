"""count_ours.jsonl (逓減で打ち切る既定の形)・count_ours_u.jsonl (打ち切らない `u`)・count_cpsat.jsonl を並べる (python agg_count.py [行数])。
当方は前処理の後の問題で数え、CP-SAT は自分の前処理の回りごとの縦のくくり出し (FindBigVerticalLinearOverlap の #saved_nz の和) なので、
土台の問題が違う (同じ数にはならない)。"""
import json, sys
L = lambda f: {r["problem"]: r for r in map(json.loads, open(f))}
O, U, C = L("count_ours.jsonl"), L("count_ours_u.jsonl"), L("count_cpsat.jsonl")
N = int(sys.argv[1]) if len(sys.argv) > 1 else 60
ps = sorted(set(O) | set(U) | set(C), key=lambda p: -max(U.get(p, {}).get("saved") or 0, C.get(p, {}).get("saved") or 0))
print(f"{'問題':30s} {'非零':>9s} | {'打切り 減る':>11s} {'秒':>6s} {'止':>2s} | {'打切りなし':>11s} {'秒':>7s} | {'CP-SAT':>9s}")
for p in ps[:N]:
    o, u, c = O.get(p, {}), U.get(p, {}), C.get(p, {})
    if not (u.get("saved") or c.get("saved") or o.get("saved")):
        continue
    print(f"{p:30s} {u.get('nnz', 0):9d} | {o.get('saved', 0) or 0:11d} {o.get('secs', 0) or 0:6.2f} {'逓' if o.get('budget') else ('期' if o.get('stopped') else ''):>2s} |"
          f" {u.get('saved', 0) or 0:11d} {u.get('secs', 0) or 0:7.2f} | {c.get('saved', 0) or 0:9d}")
for name, R in (("打切り", O), ("打切りなし", U)):
    ok = [r for r in R.values() if r.get("status") == "ok"]
    print(f"{name}: 減る問題 {sum((r.get('saved') or 0) > 0 for r in ok)}、減る非零の合計 {sum(r.get('saved') or 0 for r in ok)}、"
          f"数えの時間 合計 {sum(r.get('secs') or 0 for r in ok):.1f} 秒・1 秒超 {sum((r.get('secs') or 0) > 1 for r in ok)} 問・5 秒超 {sum((r.get('secs') or 0) > 5 for r in ok)} 問、"
          f"逓減で止めた {sum(bool(r.get('budget')) for r in ok)} 問、期限で止めた {sum(bool(r.get('stopped')) for r in ok)} 問")
print(f"CP-SAT: 減る問題 {sum((r.get('saved') or 0) > 0 for r in C.values())}")
