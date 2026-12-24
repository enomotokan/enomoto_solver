"""lpstall coll (FMjE): 同じ問題・種の切 (off)・入 (on) のログを、時刻・秒・手間の数を伏せて 1 行ずつ比べ、最初に違う行を出す (道筋が分かれた所)。
PRICEDROP の行と、反復の数そのものしか違わない行 (LP の反復の数だけが違う) は飛ばさない。python3 diverge.py 問題 種"""
import gzip, re, sys
p, s = sys.argv[1], sys.argv[2]
mask = [(re.compile(r"\d+ (LP )?iter(ation)?s"), "<it>"), (re.compile(r"iters \d+"), "<it>"), (re.compile(r"rate [\d.e+-]+/s"), "<rate>"), (re.compile(r"average [\d.e+-]+/s"), "<rate>"), (re.compile(r"\(?\d+\.\d+s\)?"), "<s>"), (re.compile(r"\d+\.\d+ ?(tick-s|ms|us|s)\b"), "<t>"), (re.compile(r"TICKS.*"), "<ticks>"), (re.compile(r"elapsed \S+|t \d+\.\d+|at \d+\.\d+"), "<t>")]
def lines(tag):
    out = []
    for l in gzip.open(f"logs/{tag}_{p}_s{s}_ours.log.gz", "rt", errors="replace"):
        if not l.startswith("MIP") or any(k in l for k in ("PRICEDROP", "RANGECHK", "work", "TIMEDEP", "budget", "ticks", "secs", "LCGBANK", "ROOTCAP", "STAGEEFF")): continue
        for r, t in mask: l = r.sub(t, l)
        out.append(l.rstrip())
    return out
a, b = lines("off"), lines("on")
for i, (x, y) in enumerate(zip(a, b)):
    if x != y:
        print(f"{p} 種 {s}: 行 {i} で分かれる\n  切: {x[:240]}\n  入: {y[:240]}")
        break
else:
    print(f"{p} 種 {s}: 比べた {min(len(a), len(b))} 行は同じ")
