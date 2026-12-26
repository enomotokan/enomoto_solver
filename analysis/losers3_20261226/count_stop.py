"""既存のログ (gz) で、外側の根のサブ MIP が成果連動の打ち切りで止まった回を数える: python3 count_stop.py <ログ...>
外側の暫定解より悪い解しか持たずに、ノード上限 500 の手前で NodeLimit になった SUBFIX の回を「悪い解で止まった」とする (最小化形の値で比べる)"""
import collections, gzip, re, sys
from pathlib import Path
C = collections.defaultdict(lambda: [0, 0, 0, set()])
for f in sys.argv[1:]:
    p = Path(f); inc = float("inf"); last = None
    try: L = (gzip.open(f, "rt", errors="replace") if f.endswith("gz") else open(f, errors="replace")).read().splitlines()
    except Exception: continue
    for l in L:
        if m := re.search(r"MIP: new incumbent (\S+) at", l): inc = float(m[1])
        elif m := re.search(r"  sub-MIP: .*status (\w+), nodes (\d+), objective (?:Some\((\S+?)\)|None)", l): last = (m[1], int(m[2]), float(m[3]) if m[3] else None)
        elif m := re.search(r"SUBFIX (\S+) try \d+: .*status Some\((\w+)\), nodes (\d+), accepted (\w+)", l):
            k = C[p.name]; k[0] += 1
            if m[2] == "NodeLimit" and int(m[3]) < 500:
                k[1] += 1
                if last and last[1] == int(m[3]) and last[2] is not None and inc < float("inf") and last[2] >= inc: k[2] += 1; k[3].add(f"{m[1]}:{m[3]}n sub {last[2]:.6g} inc {inc:.6g}")
for n, k in sorted(C.items()):
    if k[1]: print(n, "SUBFIX", k[0], "上限前の停止", k[1], "うち悪い解", k[2], *sorted(k[3])[:3])
print("ログ", len(sys.argv) - 1, "SUBFIX のあるログ", len(C), "上限前の停止あり", sum(k[1] > 0 for k in C.values()), "悪い解で停止あり", sum(k[2] > 0 for k in C.values()))
