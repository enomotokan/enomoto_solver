"""run.py の結果 (P58・lcgproof) を集計する: python analysis/earlyheur_20261213/summ.py [--arms A,B] [ファイル ...] (既定は res_s*.jsonl)
集合 (p58・proof) とスレッド数ごとに、腕 A と B (既定 eh と def。SHIFT_HEURS の比べは --arms sh1,def や noinc,def) の両方がある組で:
- 解けた数 (optimal・infeasible)、秒のずらした幾何平均 (ずらし 1 秒、時間切れは上限の秒) と比 eh/def
- 最初の解の秒 (result.trace の最初、なければ上限) の幾何平均と比
- 1.3 倍を超えて違った組 (どちらかが 1 秒以上)、状態が違う組
- EARLYHEUR が解を出した組"""
import json, sys, glob, math, collections
from pathlib import Path
D = Path(__file__).resolve().parent
args = sys.argv[1:]
A, B = "eh", "def"
if args[:1] == ["--arms"]:
    A, B = args[1].split(","); args = args[2:]
FS = args or sorted(glob.glob(str(D / "res_s*.jsonl")))
R = {}
for F in FS:
    for l in open(F):
        if l.strip():
            r = json.loads(l)
            if r["result"].get("status") in ("crash", "fetch_error"):
                R.setdefault((r["problem"], r["set"], r["cfg"], r["seed"]), r)
            else:
                R[(r["problem"], r["set"], r["cfg"], r["seed"])] = r
print("行", len(R), "版", sorted({r.get("commit") for r in R.values()}), "機械", collections.Counter(r.get("cpu") for r in R.values()))
SOLVED = ("optimal", "infeasible")
def secs(r):
    res = r["result"]
    return res.get("time", r["tl"]) if res.get("status") in SOLVED else r["tl"]
def first(r):
    tr = r["result"].get("trace") or []
    return tr[0][0] if tr else r["tl"]
def sgm(v, s=1.0):
    return math.exp(sum(math.log(x + s) for x in v) / len(v)) - s if v else float("nan")
for pset in sorted({k[1] for k in R}):
    for th in ("t1", "t4"):
        pairs = []
        for (p, ps, c, s), r in sorted(R.items()):
            if ps != pset or c != f"{A}_{th}": continue
            d = R.get((p, ps, f"{B}_{th}", s))
            if d: pairs.append((p, s, r, d))
        if not pairs: continue
        st = collections.Counter()
        for p, s, e, d in pairs:
            st["eh"] += e["result"].get("status") in SOLVED; st["def"] += d["result"].get("status") in SOLVED
            st["crash_eh"] += e["result"].get("status") in ("crash", "killed"); st["crash_def"] += d["result"].get("status") in ("crash", "killed")
        te, td = [secs(e) for *_, e, _ in pairs], [secs(d) for *_, d in pairs]
        fe, fd = [first(e) for *_, e, _ in pairs], [first(d) for *_, d in pairs]
        print(f"\n== {pset} {th}: 組 {len(pairs)}、解けた {A} {st['eh']} / {B} {st['def']}、crash・killed {A} {st['crash_eh']} / {B} {st['crash_def']}")
        print(f"   秒の sgm (ずらし 1): {A} {sgm(te):.2f} / {B} {sgm(td):.2f} = {sgm(te) / sgm(td):.3f}")
        print(f"   最初の解の秒の sgm (ずらし 1): {A} {sgm(fe):.2f} / {B} {sgm(fd):.2f} = {sgm(fe) / sgm(fd):.3f}")
        for p, s, e, d in pairs:
            a, b = secs(e), secs(d)
            if e["result"].get("status") != d["result"].get("status") or (max(a, b) >= 1 and (a + 1) / (b + 1) > 1.3) or (max(a, b) >= 1 and (b + 1) / (a + 1) > 1.3):
                print(f"   {p} 種 {s}: {A} {e['result'].get('status')} {a:.1f}s / {B} {d['result'].get('status')} {b:.1f}s (最初の解 {first(e):.2f} / {first(d):.2f})")
print("\nEARLYHEUR が解を出した組:")
for k, r in sorted(R.items()):
    for l in r["result"].get("early") or []:
        if "found none" not in l:
            print(" ", k, l[:200])
