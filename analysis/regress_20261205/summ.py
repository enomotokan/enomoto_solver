"""res.jsonl の 1 行ずつ: 問題・スレッド・種・組・状態・秒・ノード・根の下界・最適値を見つけた時刻 (最後の改善)・見つけてからの秒。
使い方: python summ.py [res.jsonl]"""
import json, re, sys
from pathlib import Path
for l in open(sys.argv[1] if len(sys.argv) > 1 else "res.jsonl"):
    r = json.loads(l); x = r["result"]; tr = x.get("trace") or []
    tl = round(tr[-1][0]) if tr else None
    lg = Path(__file__).parent / "logs" / f'{r["name"]}.log'
    if tl is None and lg.exists():  # run.py は trace を残さないので、ログの new incumbent の時刻から
        ts = re.findall(r"new incumbent \S+ at node \d+ \(([0-9.]+)s\)", lg.read_text(errors="replace"))
        tl = round(float(ts[-1])) if ts else None
    print(f'{r["problem"]:14s} {r["threads"]}T s{r["seed"]} {r["tag"]:8s} {x["status"]:10s} {x["time"]:6.1f} {x["nodes"]:>8} '
          f'root {x["root_bound"]:.2f} 最後の改善 {tl} 証明 {round(x["time"] - tl) if tl is not None else None} 目的 {x["objective"]}')
