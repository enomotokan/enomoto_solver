"""AGE の半分・1/4・2 倍の比べ (res_age.jsonl) の集計: python3 age_summ.py [スレッド] → 表。
解けた組は秒、時間切れの組は 300 秒でのノード数 (1 秒あたり) と、終わりの相対ギャップを並べる。池の伝播の秒は TREECONF の行から。"""
import json, re, sys
th = int(sys.argv[1]) if len(sys.argv) > 1 else 1
ARMS = ["age2000", "age1000", "age500", "age250"]
R = {}
for l in open("res_age.jsonl"):
    r = json.loads(l)
    if r["threads"] != th: continue
    R.setdefault((r["problem"], r["seed"]), {})[r["arm"]] = r
def cell(r):
    if not r: return "-"
    x = r["result"]; st = x.get("status")
    pp = ""
    for d in r["deep"]:
        m = re.search(r"clause pool propagation ([0-9.]+)s", d)
        if m: pp = f", 池 {float(m[1]):.1f}s"
    if st == "optimal": return f"{x['time']:.1f} 秒 ({x.get('nodes')}){pp}"
    ob, bd = x.get("objective"), x.get("bound")
    gap = abs(ob - bd) / max(1e-9, abs(ob)) if ob is not None and bd is not None else None
    return f"{st} {x.get('nodes')} ノード, gap {gap:.4f}{pp}" if gap is not None else f"{st} {x.get('nodes')} ノード{pp}"
print(f"| 問題 | 種 | " + " | ".join(ARMS) + " |"); print("|---|---|" + "---|" * len(ARMS))
for (p, s), d in R.items(): print(f"| {p} | {s} | " + " | ".join(cell(d.get(a)) for a in ARMS) + " |")
