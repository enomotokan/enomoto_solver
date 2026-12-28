"""python3 sumz.py res.jsonl: DSE_LAZY=t の害の比べ (札 zdef_t1・zt_t1、300 秒)。1 組 1 行で 既定 → t。"""
import json, sys
R = {(r["problem"], r["seed"], r["tag"]): r["result"] for r in map(json.loads, open(sys.argv[1])) if r["tag"] in ("zdef_t1", "zt_t1")}
f = lambda x: "-" if x is None or abs(x) > 1e19 else f"{x:.8g}"
print("| 問題 | 種 | 状態 | 秒 | ノード | 解 | 下界 |\n|---|---|---|---|---|---|---|")
for (p, s, t), a in R.items():
    b = R.get((p, s, "zt_t1"))
    if t != "zdef_t1" or b is None: continue
    g = lambda k, h=str: f"{h(a.get(k))} → {h(b.get(k))}" if h(a.get(k)) != h(b.get(k)) else f"同じ ({h(a.get(k))})"
    print(f"| {p} | {s} | {g('status')} | {(a.get('time') or 0):.0f} → {(b.get('time') or 0):.0f} | {a.get('nodes')} → {b.get('nodes')} | {g('objective', f)} | {g('bound', f)} |")
