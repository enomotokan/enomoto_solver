"""rx.sh の集計: 打ち切りで終わった求解を解き直した問題と回数 (止めの訳ごと)。時刻・取り消しは終わり際のものなので分けて出す"""
import gzip, json, re, glob
from collections import Counter
for th in (1, 4):
    n = 0; out = []
    for f in sorted(glob.glob(f"logs/rx/*_t{th}.log.gz")):
        t = gzip.open(f, "rt").read(); n += 1; c = Counter(re.findall(r"^RETRYEXT m \d+ stop (\w+)", t, re.M)); j = [json.loads(l) for l in t.split("\n") if l.startswith("{")]
        if c: out.append((f.split("/")[-1][:-10], j[-1]["status"] if j else "?", round(j[-1]["time"], 1) if j else 0, dict(c)))
    print(f"{th}T: {n} 問、解き直しのあった {len(out)}、うち反復の上限・目的値で止まったもの {sum(any(k in ('IterationLimit', 'ObjectiveBound') for k in o[3]) for o in out)}")
    for o in out: print("  ", *o)
