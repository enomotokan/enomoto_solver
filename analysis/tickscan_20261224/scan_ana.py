"""scan.py の結果の集計: 段ごとに 正味の CPU 秒 / 手間の秒 を足し合わせ、問題ごとの比の外れも出す。
python3 scan_ana.py scan_p58.jsonl scan_coll.jsonl > scan_table.md
段は「正味の CPU 秒の和が 1 秒以上」か「1 問で 0.5 秒以上」のものだけ。比は (CPU 秒) / (手間の秒 + 1 ms x 回数の下駄なし、0 割りは inf)。"""
import json, sys
from collections import defaultdict
rows = [json.loads(l) for f in sys.argv[1:] for l in open(f)]
rows = [r for r in rows if r["tk"]]
tot = defaultdict(lambda: [0, 0.0, 0.0]); per = defaultdict(list)
for r in rows:
    all_c, all_t = r["tk"]["rest"][3], r["tk"]["rest"][4]
    r["ratio"] = all_c / max(all_t, 1e-9)
    for k, (n, c, t, _, _) in r["tk"].items():
        k = k.removeprefix("s:")
        e = tot[k]; e[0] += n; e[1] += c; e[2] += t; per[k].append((c, t, r["problem"], all_c))
rat = lambda c, t: float("inf") if t <= 1e-6 else c / t
print(f"問題 {len(rows)}。全体の比 (CPU 秒 / 手間の秒) の中央値 {sorted(r['ratio'] for r in rows)[len(rows)//2]:.2f}\n")
print("| 段 | 回数 | 正味 CPU 秒 | 手間の秒 | 比 | 漏れた秒 (CPU - 手間) の大きい問題 (CPU 秒 / 手間の秒, 全体の CPU 秒) |\n|---|---|---|---|---|---|")
for k, (n, c, t) in sorted(tot.items(), key=lambda x: -x[1][1]):
    pk = defaultdict(lambda: [0.0, 0.0, 0.0])
    for a, b, p, al in per[k]: pk[p][0] += a; pk[p][1] += b; pk[p][2] = al
    bad = sorted(((a - b, p, a, b, al) for p, (a, b, al) in pk.items() if a > 0.3 and rat(a, max(b, 0)) > 2), reverse=True)
    if c < 1 and not bad: continue
    print(f"| {k} | {int(n)} | {c:.1f} | {t:.1f} | {rat(c, max(t, 0)):.2f} | " + ", ".join(f"{p} ({a:.1f}/{b:.1f}, {al:.0f})" for _, p, a, b, al in bad[:5]) + " |")
print("\n全体の比が 2 を超えた問題: " + ", ".join(f"{r['problem']} {r['ratio']:.2f}" for r in sorted(rows, key=lambda r: -r["ratio"]) if r["ratio"] > 2))
