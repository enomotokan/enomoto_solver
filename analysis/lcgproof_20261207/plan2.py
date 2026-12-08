"""補足の計測 (親の追加のお願い 1〜4) の分担表 shards2.json を作る: python analysis/lcgproof_20261207/plan2.py BUILD
- 問題は本計測と同じ 19 問 (picked.json)、腕は def の 4T だけ (木と並行に走る LCG の専用スレッドは 4T で働く)、種 1、300 秒。
- 診断: LCGPROOF (専用スレッドの中身・開いたノード) に加えて LCGWASTE (木のノードが LCG の節で刈れたか。最後の暫定解の後の分け)。
  LCGWASTE は 0 番のスレッドで節の伝播をする分だけ秒が増え、道筋は既定とずれうる (秒の比べには使わない)。"""
import json, sys
from pathlib import Path
D = Path(__file__).resolve().parent
P = json.loads((D / "picked.json").read_text())
names = [p["problem"] if isinstance(p, dict) else p for p in (P if isinstance(P, list) else P.get("picked", P))]
rows = [[p, "diag_t4", 1, 300, "proof"] for p in names]
(D / "shards2.json").write_text(json.dumps({"build": sys.argv[1], "cfgs": {"diag_t4": {"ENOMOTO_MIP_LCGWASTE": "1"}}, "shards": [rows]}, ensure_ascii=False, indent=1))
print(len(rows), "回")
