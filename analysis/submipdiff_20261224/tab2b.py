"""段 2b の表: 種 1〜4 の値@秒 (ノード)。python3 tab2b.py"""
import json
from pathlib import Path
R = [json.loads(l) for l in open(Path(__file__).resolve().parent / "res2b.jsonl")]
for it in dict.fromkeys(r["item"] for r in R):
    for a in [a for a in ("Hb", "Os") if any((r["item"], r["arm"]) == (it, a) for r in R)]:
        print(f"{it:28s} {a} " + " | ".join("{}@{:.1f} n{}".format("—" if (v := r["result"].get("objective")) is None or v > 1e30 else format(v, ".7g"), r["result"].get("time") or 0, r["result"].get("nodes")) for r in R if r["item"] == it and r["arm"] == a))
