"""種 6〜8 のログから、走ごとの CAND の判断を数える (Eug の cand_s910_Eug.jsonl と同じ形)。python3 cnt_cand.py > cand_s678_FKBv.jsonl
- ログ: ../dynparam_20261223/logs/{札}_{問題}_s{種}_ours.log.gz (台にだけある、gitignore)。
- w_lines: `CAND w` の行の数、w_diff: そのうち行末が DIFF の数。h_run・h_skipped: `CAND h` の行で行末が run・skipped の数。"""
import gzip, json
from pathlib import Path
D = Path(__file__).resolve().parent; L = D.parent / "dynparam_20261223/logs"
for j in json.load(open(D / "jobs_wh_s678.json")):
    p, _, s, _, tag, _ = j
    f = L / f"{tag}_{p}_s{s}_ours.log.gz"
    if not f.exists(): continue
    c = {"w_lines": 0, "w_diff": 0, "h_run": 0, "h_skipped": 0}
    for l in gzip.open(f, "rt", errors="replace"):
        if l.startswith("CAND w"):
            c["w_lines"] += 1; c["w_diff"] += "DIFF" in l
        elif l.startswith("CAND h"):
            t = l.rstrip().rsplit(" ", 1)[-1]
            if t == "run": c["h_run"] += 1
            elif t == "skipped": c["h_skipped"] += 1
    print(json.dumps(dict({"tag": tag, "problem": p, "seed": s}, **c)))
