"""lpstall coll (FMjE): res_pd_FMjE.jsonl と logs/ から、問題ごとに 入 (on)・切 (off) の状態・秒・目的値・PRICEDROP の A (B)・C・D・双対の反復を表にし、
(秒 + 10) の相乗平均の比 入/切 (D = 0 で切を省いた問題は 1)、解けた数、目的値の食い違い (どちらも optimal で相対 1e-6 を越える差) を出す。
正解は analysis/coll2017_20261219/solu.json (opt の値) と照らす。python3 ana_pd.py"""
import gzip, json, math, re
from pathlib import Path
D = Path(__file__).resolve().parent; ROOT = D.parents[2]
SOLU = json.load(open(ROOT / "analysis/coll2017_20261219/solu.json"))
pick = json.load(open(D / "pick.json"))
R = {}
for l in open(D / "res_pd_FMjE.jsonl"):
    r = json.loads(l); R[(r["tag"], r["problem"])] = r["result"]
pp = re.compile(r"PRICEDROP: pivot check failures (\d+) \(polish (\d+)\), dual solves with a failure (\d+), small rho rows kept (\d+), row max checks (\d+)")
pi = re.compile(r"RANGECHK: dual simplex iterations (\d+)")
def lg(t, p):
    a = it = None
    f = D / f"logs/{t}_{p}_s1_ours.log.gz"
    if not f.exists(): return None, None
    for l in gzip.open(f, "rt", errors="replace"):
        m = pp.search(l)
        if m: a = tuple(int(x) for x in m.groups())
        m = pi.search(l)
        if m: it = int(m.group(1))
    return a, it
same = lambda a, b: abs(a - b) <= 1e-6 * max(1.0, abs(a), abs(b))
sec = lambda x: x["time"] if x["status"] in ("optimal", "infeasible") else 300.0
print("| 段 | 問題 | 入 状態 秒 目的値 | 切 状態 秒 目的値 | A (B) / C / D (入) | 双対の反復 入 / 切 | 正解 | 食い違い |")
print("|---|---|---|---|---|---|---|---|")
lr, solv, bad = [], [0, 0], []
for tier, ps in pick.items():
    for p in ps:
        on, off = R.get(("on", p)), R.get(("off", p))
        if on is None: continue
        a, ion = lg("on", p); _, ioff = lg("off", p)
        s = SOLU.get(p, {}); ref = s.get("value") if s.get("kind") == "opt" else s.get("kind")
        x = off if off is not None else on
        d0 = a is not None and a[3] == 0 and off is None
        solv[0] += on["status"] in ("optimal", "infeasible"); solv[1] += x["status"] in ("optimal", "infeasible")
        lr.append(0.0 if d0 else math.log((sec(on) + 10) / (sec(x) + 10)))
        msg = []
        for t, y in (("入", on), ("切", x)):
            o = y.get("objective")
            if s.get("kind") == "opt" and y["status"] == "optimal" and o is not None and not same(o, s["value"]): msg.append(f"{t} が正解と違う")
            if s.get("kind") == "inf" and y["status"] == "optimal": msg.append(f"{t} が実行不能の問題に解")
            if s.get("kind") == "opt" and y["status"] == "infeasible": msg.append(f"{t} が実行不能と答えた")
        if on["status"] == "optimal" and x["status"] == "optimal" and not same(on["objective"], x["objective"]): msg.append("入・切で値が違う")
        bad += [(p, m) for m in msg]
        f = lambda y: f"{y['status'][:4]} {sec(y):.1f} {y.get('objective')}"
        print(f"| {tier} | {p} | {f(on)} | {'(D=0 で省略)' if d0 else f(x)} | {a[0]} ({a[1]}) / {a[2]} / {a[3]} | {ion} / {ioff if not d0 else '-'} | {ref} | {'; '.join(msg)} |" if a else f"| {tier} | {p} | {f(on)} | {f(x)} | - | {ion} / {ioff} | {ref} | {'; '.join(msg)} |")
print(f"\n{len(lr)} 問、(秒 + 10) の相乗平均の比 入/切 = {math.exp(sum(lr) / len(lr)):.4f}、解けた 入 {solv[0]} / 切 {solv[1]}、食い違い {len(bad)}: {bad}")
