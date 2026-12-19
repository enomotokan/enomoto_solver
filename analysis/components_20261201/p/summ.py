"""計測 (b) の集計 (python summ.py): P の 58 問 × {既定 def, 案 1 c1}、1 スレッド・種 1・60 秒。
分けなかった問題 (c1 の COMPSPLIT 行なし) は状態・ノード数・目的値が def と同じかを、分けた問題は差を出す。"""
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
rows = [json.loads(l) for f in sorted(HERE.glob("res_s*.jsonl")) for l in f.read_text().splitlines()]
by = {(r["problem"], r["cfg"]): r for r in rows}
probs = sorted({r["problem"] for r in rows})
same, diff, split = [], [], []
tdef, tc1 = [], []
for p in probs:
    d, c = by.get((p, "def")), by.get((p, "c1"))
    if not d or not c:
        print("足りない:", p)
        continue
    rd, rc = d["result"] or {}, c["result"] or {}
    t = lambda x: x["time"] if x.get("status") in ("optimal", "infeasible") else 60.0
    tdef.append(t(rd)); tc1.append(t(rc))
    key = lambda x: (x.get("status"), x.get("nodes"), None if x.get("objective") is None else round(x["objective"], 6))
    if c["comp"]:
        split.append((p, c["comp"][0], key(rd), round(rd.get("time", 0), 1), key(rc), round(rc.get("time", 0), 1)))
    elif key(rd) == key(rc):
        same.append(p)
    else:
        diff.append((p, key(rd), round(rd.get("time", 0), 1), key(rc), round(rc.get("time", 0), 1)))
sgm = lambda ts: math.exp(sum(math.log(x + 10) for x in ts) / len(ts)) - 10
print(f"問題 {len(probs)}: 分けない問題で def と同じ (状態・ノード・目的値) {len(same)}、違う {len(diff)}、分けた {len(split)}")
print(f"時間の幾何平均 (10 秒ずらし、解けなければ 60 秒): def {sgm(tdef):.2f} 秒、c1 {sgm(tc1):.2f} 秒 (比 {sgm(tc1)/sgm(tdef):.3f})")
print("\n分けない問題で違ったもの (状態, ノード, 目的値) 時間:")
for x in diff:
    print("  ", x)
print("\n分けた問題: COMPSPLIT 行 / def (状態, ノード, 目的値) 時間 / c1 (状態, ノード, 目的値) 時間")
for x in split:
    print("  ", x)
