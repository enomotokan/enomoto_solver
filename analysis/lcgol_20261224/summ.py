"""最大 RSS と、時間切れの暫定解の良し悪しを腕 def と並べる: python3 summ.py 結果.jsonl ... (時間の比は analysis/tickscan_20261224/ana_ab.py)"""
import json, sys
from collections import defaultdict
R = defaultdict(dict)
for f in sys.argv[1:]:
    for l in open(f):
        r = json.loads(l); a, t = r["tag"].rsplit("_", 1); R[(t, r["problem"], r["seed"])][a] = r
C = defaultdict(lambda: [0, 0, 0])
for k, d in sorted(R.items()):
    if "def" not in d: continue
    for a, r in d.items():
        if a == "def": continue
        x, y = d["def"]["result"], r["result"]; ox, oy = x.get("objective"), y.get("objective"); note = ""
        if "time_limit" in (x.get("status"), y.get("status")):
            if ox is None or oy is None: note = "" if ox is oy else "解なし"
            elif abs(ox - oy) > 1e-6 * max(1, abs(ox)): note = f"解 {ox:.8g} -> {oy:.8g} (下界 {x.get('bound')} -> {y.get('bound')})"
            C[(k[0], a)][0 if not note else 1] += 1
        m0, m1 = d["def"].get("max_rss_mb") or 0, r.get("max_rss_mb") or 0
        if note or "crash" in (x["status"], y["status"]) or abs(m1 - m0) > 200:
            print(*k, a, x["status"], "->", y["status"], f"{x.get('time')} -> {y.get('time')}", f"RSS {m0} -> {m1} MB", note)
print({f"{k}": f"時間切れの組 {v[0]+v[1]}、解が違う {v[1]}" for k, v in C.items()})
