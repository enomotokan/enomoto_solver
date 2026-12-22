#!/usr/bin/env python3
"""再スタートの後の回で、再スタート前の暫定解がどう渡ったかを記録 (-v の .log.gz) から数える。
各回 (「MIP: restart k (」の行) の後で最初に出る次の行で分ける:
- acc: 「start solution from before the restart: accepted true」
- rej: 「... accepted false」
- drop: 「the start solution is not feasible in the presolved problem; dropped」(前処理の後の問題で実行不能で捨てた)
- noinc: 再スタートの前に暫定解がない (それまでに「new incumbent」の行がない)
- none: 暫定解はあったのにどの行も出ず「SHRINK presolve end: restart k」に来た
使い方: count.py <出力の json> <ログ ...>"""
import gzip, json, re, sys
from collections import Counter

R = re.compile(r"^\[\s*[0-9.]+\] MIP: restart (\d+) \(")


def scan(path):
    out = []
    inc = False
    cur = None
    with gzip.open(path, "rt", errors="replace") as f:
        for line in f:
            s = line.split("] ", 1)[-1] if line.startswith("[") else line
            if cur is None and "MIP: new incumbent" in s:
                inc = True
            m = R.match(line)
            if m and cur is None:
                cur = int(m.group(1))
                continue
            if cur is not None:
                k = None
                if s.startswith("MIP: start solution from before the restart: accepted true"):
                    k = "acc"
                elif s.startswith("MIP: start solution from before the restart: accepted false"):
                    k = "rej"
                elif s.startswith("MIP: the start solution is not feasible in the presolved problem; dropped"):
                    k = "drop" + ("_ref" if "RINS reference" in s else "")
                elif s.startswith(f"MIP: SHRINK presolve end: restart {cur},"):
                    k = "none" if inc else "noinc"
                if k:
                    out.append((cur, k if inc or k != "none" else "noinc"))
                    cur = None
                    inc = True if k in ("acc",) else inc
    return out


res = {}
for p in sys.argv[2:]:
    res[p] = scan(p)
json.dump(res, open(sys.argv[1], "w"), indent=1)
c = Counter(k for v in res.values() for _, k in v)
print("passes", sum(c.values()), dict(c))
for p, v in res.items():
    if any(k.startswith("drop") or k in ("rej", "none") for _, k in v):
        print(p.split("/")[-1], v)
