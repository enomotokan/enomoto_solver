"""count_ours.jsonl と count_cpsat.jsonl を並べる (python agg_count.py)。当方は前処理の後の問題で数え、CP-SAT は自分の前処理の回りごとの
縦のくくり出し (FindBigVerticalLinearOverlap の #saved_nz の和) なので、土台の問題が違う (同じ数にはならない)。"""
import json
O = {r["problem"]: r for r in map(json.loads, open("count_ours.jsonl"))}
C = {r["problem"]: r for r in map(json.loads, open("count_cpsat.jsonl"))}
ps = sorted(set(O) | set(C), key=lambda p: -max(O.get(p, {}).get("saved") or 0, C.get(p, {}).get("saved") or 0))
no, nc, both = 0, 0, 0
print(f"{'問題':32s} {'当方 減る非零':>12s} {'/ 非零':>9s} {'割合':>6s} {'塊':>6s} {'最大':>9s} {'秒':>7s} | {'CP-SAT 減る非零':>14s} 回りごと")
for p in ps:
    o, c = O.get(p, {}), C.get(p, {})
    so, sc = o.get("saved") or 0, c.get("saved") or 0
    no += so > 0; nc += sc > 0; both += so > 0 and sc > 0
    if so == 0 and sc == 0:
        continue
    big = "x".join(map(str, o["big"])) if o.get("big") else "-"
    frac = f"{so / o['nnz']:.0%}" if o.get("nnz") else "-"
    print(f"{p:32s} {so:12d} {o.get('nnz', 0):9d} {frac:>6s} {o.get('blocks', 0):6d} {big:>9s} {o.get('secs', 0):7.2f} | {sc:14d} {[b for _, b in c.get('vertical', [])][:4]}")
print(f"当方で減る問題 {no}、CP-SAT で減る問題 {nc}、両方 {both} (当方 {len(O)} 問・CP-SAT {len(C)} 問を数えた)")
slow = sorted((o for o in O.values() if o.get("secs")), key=lambda o: -o["secs"])[:8]
print("数えの時間の長い問題:", [(o["problem"], o["secs"]) for o in slow])
