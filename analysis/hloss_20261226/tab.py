"""表: python tab.py。list.json の順に、前の記録と今回の秒・ノード・比 (秒+10)。"""
import json
R={(r["problem"],r["solver"]):r["result"] for r in map(json.loads,open("res.jsonl"))}
ok=lambda r:r["status"].lower()[:3] in ("opt","inf")
for p in json.load(open("list.json")):
    a,h=R.get((p,"ours")),R.get((p,"highs"))
    if not a or not h: print(p,"欠け"); continue
    f=lambda r:("" if ok(r) else ">")+f"{r.get('time') or 300:.1f}"
    k=((a.get("time") or 300)+10)/((h.get("time") or 300)+10)
    print(f"{p:26} 当方 {f(a):>7} ({a.get('nodes')}) HiGHS {f(h):>7} ({h.get('nodes')}) 比 {k:.2f} 目的 {a.get('objective')} / {h.get('objective')} 界 {a.get('bound')} / {h.get('bound')} {a['status']} {h['status']}")
