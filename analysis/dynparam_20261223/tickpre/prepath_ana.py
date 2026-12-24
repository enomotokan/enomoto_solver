"""prepath.py の結果の比べ: python3 prepath_ana.py <prepath.jsonl>
問題ごとに、前処理のログと前処理の後の大きさが 2 つの腕で同じか、最初に違う行、止めの行 (時間・手間の上限・止めの合図で
やめた旨) が片方にだけ出るかを出す。"""
import json, re, sys
STOP = re.compile(r"stopp|time limit|deadline|budget|cap\b|capped|out of time|halt", re.I)
d = {}
for l in open(sys.argv[1]):
    r = json.loads(l)
    d.setdefault(r["problem"], {})[r["arm"]] = r
same, diff = [], []
for p, a in d.items():
    if len(a) < 2:
        continue
    b, n = a["B"], a["N"]
    if b["log"] == n["log"] and b["size"] == n["size"]:
        same.append(p)
        continue
    diff.append(p)
    k = next((i for i, (x, y) in enumerate(zip(b["log"], n["log"])) if x != y), min(len(b["log"]), len(n["log"])))
    sb = {x for x in b["log"] if STOP.search(x)}
    sn = {x for x in n["log"] if STOP.search(x)}
    print(f"## {p}: 大きさ {b['size']} → {n['size']}、ログ {len(b['log'])} → {len(n['log'])} 行、最初に違うのは {k + 1} 行目")
    if k < len(b["log"]):
        print("   B:", b["log"][k][:240])
    if k < len(n["log"]):
        print("   N:", n["log"][k][:240])
    for x in sorted(sn - sb):
        print("   N にだけある止めの行:", x[:240])
    for x in sorted(sb - sn):
        print("   B にだけある止めの行:", x[:240])
print(f"\n前処理の道筋が同じ {len(same)} 問: {', '.join(same)}")
print(f"違う {len(diff)} 問: {', '.join(diff)}")
