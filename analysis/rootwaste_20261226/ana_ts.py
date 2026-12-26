"""ts_heavy7.jsonl (TKSCAN=2) の段ごとの正味の CPU 秒と手間の秒を、(CPU 秒 − 手間の秒) の大きい順に出す。python3 ana_ts.py [上位] [最小の CPU 秒]
TKSCAN の各段は [回数, 正味 CPU 秒, 正味の手間の秒, 総 CPU 秒, 総手間の秒, ...]"""
import json, sys
N = int(sys.argv[1]) if len(sys.argv) > 1 else 8; MIN = float(sys.argv[2]) if len(sys.argv) > 2 else 2.0
rows = []
for l in open("ts_heavy7.jsonl"):
    r = json.loads(l); tk = r.get("tk") or {}
    tot_c = sum(v[1] for v in tk.values()); tot_t = sum(v[2] for v in tk.values())
    print(f"== {r['problem']}: {r['result'].get('status')} 段の正味の合計 CPU {tot_c:.1f} 秒 / 手間 {tot_t:.1f} 秒")
    for k, v in sorted(tk.items(), key=lambda e: -(e[1][1] - e[1][2]))[:N]:
        if v[1] < MIN: continue
        print(f"  {k:28} 回 {int(v[0]):7d}  CPU {v[1]:7.1f}  手間 {v[2]:7.1f}  比 {v[1]/max(v[2],1e-9):7.2f}  差 {v[1]-v[2]:6.1f}")
        rows.append((r["problem"], k, v[1], v[2]))
