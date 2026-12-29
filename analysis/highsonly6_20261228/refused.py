# 根の終わりの再スタートの判定で、縮み (shrink) が SH 以上なのに「しない」になった走を数える。使い方: python3 refused.py [SH=0.3]
import gzip, json, re, sys
from pathlib import Path
D = Path(__file__).parent; SH = float(sys.argv[1]) if len(sys.argv) > 1 else 0.3
R = {(r["p"], r["q"], r["who"]): r for r in map(json.loads, open(D / "res.jsonl"))}
E = re.compile(r"ROOTRESTART2 end: next stage (\S+)s x shrink (\S+) vs restart cost (\S+)s \((\w+)\).*sigmoid (\S+) -> restart (\w+)")
for (p, q, w), r in sorted(R.items()):
    f = D / f"logs/{p}_q{q}_{w}.log.gz"
    if w in ("highs", "hsol") or not f.exists(): continue
    last = None; n = 0
    def out():
        if last and last[5] == "false" and float(last[1]) >= SH:
            print(f"{p[:14]:14} q{q} {w:5} 根{n} 次の段 {last[0]:>7} 縮み {last[1]} 費用 {last[2]:>7} ({last[3]}) sigmoid {last[4]} | {r['status']} {r.get('objective')} {r.get('bound')} {r['time']:.0f}秒")
    for l in gzip.open(f, "rt", errors="replace"):
        if m := E.search(l): last = m.groups()
        elif re.match(r"MIP: restart \d+ \(", l) or l.startswith("TRSTAT: tree start"): out(); last = None; n += l.startswith("MIP: restart")
    out()
