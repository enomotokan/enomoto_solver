"""run.py の結果の表 (README.md): python3 ana.py <res jsonl>
当方の秒を、前処理の前置きの FJ・Local-MIP (PRECHAIN L)、根の発見法 (解なしで終わったものの秒の和)、木 (木の始めから終わり)、残りに分ける。
「解探しの秒」= PRECHAIN L + 根の発見法。HiGHS は秒・ノード・再スタート。"""
import json, sys

rows = [json.loads(l) for l in open(sys.argv[1])]
print("| 問題 | 当方の秒 | うち PRECHAIN L | うち根の発見法 | うち木 | 解探しの割合 | 当方のノード | HiGHS の秒 | HiGHS のノード | HiGHS の再スタート |")
print("|---|---|---|---|---|---|---|---|---|---|")
tot = {"t": 0.0, "pc": 0.0, "h": 0.0, "tree": 0.0, "hi": 0.0}
for r in rows:
    o, h = r["ours"], r["highs"]
    t = o["time"] or 0.0
    pc = o["prechain"] or 0.0
    hs = sum(o["heur"].values())
    tree = (o["finish"] - o["tree_start"]) if o["finish"] is not None and o["tree_start"] is not None else 0.0
    st = "" if o["status"] == "infeasible" else f" ({o['status']})"
    hst = "" if h["status"] == "Infeasible" else f" ({h['status']})"
    share = (pc + hs) / t if t > 0 else 0.0
    print(f"| {r['problem']} | {t:.2f}{st} | {pc:.2f} | {hs:.2f} | {tree:.2f} | {share:.0%} | {o['nodes']} | {h['time']:.2f}{hst} | {h['nodes']} | {h['restarts']} |")
    if o["status"] == "infeasible":
        tot["t"] += t; tot["pc"] += pc; tot["h"] += hs; tot["tree"] += tree
        tot["hi"] += min(h["time"], r["tl"])
n = sum(1 for r in rows if r["ours"]["status"] == "infeasible")
print(f"\n当方が実行不能と示した {n} 問の合計: 当方 {tot['t']:.1f} 秒 (PRECHAIN L {tot['pc']:.1f} 秒・根の発見法 {tot['h']:.1f} 秒・木 {tot['tree']:.1f} 秒)、"
      f"同じ問題の HiGHS {tot['hi']:.1f} 秒 (時間切れは上限で数える)")
