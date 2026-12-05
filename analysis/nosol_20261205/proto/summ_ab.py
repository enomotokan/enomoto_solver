"""型 A・B の 6 問 × 4 腕 (res_ab.jsonl と logs/) をまとめる。

使い方: python summ_ab.py > summ_ab.txt
列: 解の有無・目的値・最初の解の秒・下界・節点・根の LP の秒・根のカットの最後の回・CUTHARD/ROOTFJ の行
"""
import gzip, json, os, re

D = os.path.dirname(os.path.abspath(__file__))
rows = [json.loads(l) for l in open(os.path.join(D, "res_ab.jsonl"))]


def logscan(p, t, arm):
    f = os.path.join(D, "logs", f"{p}_t{t}_{arm}.log.gz")
    if not os.path.exists(f):
        return {}
    last_round, hard, rootfj, joined = -1, [], [], None
    for l in gzip.open(f, "rt", errors="replace"):
        m = re.search(r"cut round (\d+)", l)
        if m:
            last_round = max(last_round, int(m.group(1)))
        if "CUTHARD" in l:
            hard.append(l.strip())
        if "ROOTFJ" in l:
            rootfj.append(l.strip())
        if "FJ thread joined" in l:
            joined = l.strip()
    return {"round": last_round, "hard": hard, "rootfj": rootfj, "joined": joined}


def f(x, n=2):
    return "-" if x is None else (f"{x:.{n}f}" if isinstance(x, float) else str(x))


print(f"{'問題':24s} T  腕    状態        目的値          最初の解  下界            節点 根LP秒  カット回")
for r in rows:
    res, p, t, arm = r["result"], r["problem"], r["threads"], r["arm"]
    s = logscan(p, t, arm)
    print(f"{p:24s} {t}  {arm:5s} {res['status']:11s} {f(res['objective'],4):15s} {f(res['first_solution_time'],1):8s} "
          f"{f(res['bound'],4):15s} {res['nodes']:4d} {f(res['root_lp_time'],1):6s} {s.get('round','-')}")
    for l in s.get("hard", [])[:3] + s.get("rootfj", [])[:2]:
        print("      " + l[:200])
