"""old (SKIPTRIED=0) と new (既定) の網の検出の比べ: python cmp.py。各ログの最初の MCF detect 行の網の部分と秒、MCF_TIME の extract_base・extract_repaired の秒。"""
import re
from pathlib import Path
D = Path(__file__).resolve().parent
probs = []
for f in sorted((D / "logs").glob("*_t1_s1_old*_tl120.log")):
    probs.append(f.name.split("_t1_s1_")[0] + "|" + f.name.split("_t1_s1_")[1].split("_tl")[0])
for key in probs:
    p, tag = key.split("|")
    out = []
    for t in (tag, tag.replace("old", "new")):
        f = D / "logs" / f"{p}_t1_s1_{t}_tl120.log"
        if not f.exists():
            out.append("-"); continue
        s = f.read_text()
        m = re.search(r"MCF detect: .*?commodities (\d+) .*?\| networks \[([^\]]*)\].*?repaired (\d+).*?\| ([0-9.]+)s$", s, re.M)
        tm = sum(float(x) for x in re.findall(r"MCF_TIME extract_(?:base|repaired[^:]*): ([0-9.]+)s", s))
        out.append((m.group(2), m.group(3), m.group(4), round(tm, 3)) if m else ("(no MCF detect)", "", "", round(tm, 3)))
    same = "同じ" if out[0][:2] == out[1][:2] else "違う"
    print(f"{p:24s} {tag:5s} old {out[0]} | new {out[1]} | {same}")
