"""4T の「判断が分かれた組だけ」の比 (種 1・3、ログがここの台にある分)。python3 ana_fired.py
- 腕 a と b の組は、どちらかの走のログに、a と b の欄が違う `CAND3` の行 (BLOCKED でない) があれば「分かれた」とする。
  分かれなかった組は、2 腕とも同じ判断の道筋なので、比の差は 4T の揺れと見る。
- 比は (秒 + 10) の相乗平均。問題ごとに平均してから問題で平均する。"""
import gzip, json, math, re
from pathlib import Path
D = Path(__file__).resolve().parent; L = D.parent / "dynparam_20261223/logs"
P = json.load(open(D / "selected.json"))["t4"]
R = {}
for l in open(D / "res_t4_FKBv.jsonl"):
    r = json.loads(l); x = r["result"]; ok = x["status"] == "optimal"
    R[(r["problem"], r["seed"], r["tag"][4:-3])] = x["time"] if ok else 300
COL = {"0": 0, "WS": 1, "WSh": 2, "WShb": 3}
def dec(p, s, arm):
    out = []
    for l in gzip.open(L / f"wsh_{arm}_t4_{p}_s{s}_t4_ours.log.gz", "rt", errors="replace"):
        if l.startswith("CAND3") and "BLOCKED" not in l:
            m = re.search(r"restarts \d+ 0 (\w+) WS (\w+) WSh (\w+) WShb (\w+)", l)
            if m: out.append(m.groups())
    return out
for a, b in (("0", "WShb"), ("0", "WS"), ("WS", "WShb")):
    per, n, nf = {}, 0, 0
    for p in P:
        for s in (1, 3):
            if (p, s, a) not in R or (p, s, b) not in R: continue
            n += 1
            f = any(d[COL[a]] != d[COL[b]] for arm in (a, b) for d in dec(p, s, arm))
            if f:
                nf += 1; per.setdefault(p, []).append(math.log(R[(p, s, b)] + 10) - math.log(R[(p, s, a)] + 10))
    v = [sum(x) / len(x) for x in per.values()]
    print(f"{b} / {a}: 分かれた組 {nf} / {n} (問題 {len(v)}) 比 {math.exp(sum(v) / len(v)) if v else float('nan'):.3f}  "
          + ", ".join(f"{p} {math.exp(sum(x) / len(x)):.2f}({len(x)})" for p, x in per.items()))
