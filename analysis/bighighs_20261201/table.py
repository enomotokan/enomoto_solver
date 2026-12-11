"""段階ごとの表と差の型分け (2026-12-01): python table.py > table.md
res_s*.jsonl と logs/ を読み、問題ごとに当方と HiGHS の段階 (前処理・根の最初の LP・根の残り (カット・発見法など)・木) の秒、前処理の後の大きさ、
根の LP の反復、ノード数、ノードあたりの秒、最大 RSS を並べる。
段階: 当方の「前処理」= MIP の時計の前 (premip、LP プロービングが根の LP を解いたならその秒を引く) + 区間の始めの前段 (pre_in)、
「根の LP」= 最初の根の LP、「根の残り」= 全体 − 前処理 − 根の LP − 木 (カット・根の発見法・裏のカットの待ち・再スタートの根)、「木」= tree search の区間。
HiGHS の「前処理」= 最初の前処理、「根の LP」= 前処理の後〜木の表で下界が有限で LpIters が正の最初の行、「根の残り」= そこ〜処理済みのノードが正の最初の行、
「木」= その後。どちらも時間切れの回は 600 秒で打つ。"""
import json, glob, math, sys
from pathlib import Path
D = Path(__file__).resolve().parent
sys.path.insert(0, str(D))
import stages  # noqa: E402
TL = 600.0
R = {}
for f in sorted(glob.glob(str(D / "res_s*.jsonl"))):
    for l in open(f):
        d = json.loads(l); R[(d["problem"], d["solver"])] = d
probs = json.loads((D / "probs.json").read_text())["probs"]
def ok(st): return str(st).lower() == "optimal"
def stg(p, kind):
    f = D / "logs" / f"{p}_{kind}_s1.log.gz"
    if not f.exists(): return None
    if kind == "ours":
        s = stages.ours(str(f)); tot = min(s["total"] or TL, TL)
        pre = s["premip"] + s["pre_in"]; lp = s["rootlp"] or 0.0; tree = s["tree"]
        return dict(s, T=tot, PRE=pre, LP=lp, ROOT=max(0.0, tot - pre - lp - tree), TREE=tree)
    s = stages.highs(str(f)); tot = min(s["total"] or TL, TL)
    pre = s["presolve"] or 0.0
    lp = s["rootlp"] if s["rootlp"] is not None else tot - pre
    tree = s["tree"] if s["rootend"] else 0.0
    return dict(s, T=tot, PRE=pre, LP=lp, ROOT=max(0.0, tot - pre - lp - tree), TREE=tree)
rows = []
for pr in probs:
    p = pr["problem"]
    if (p, "ours") not in R or (p, "highs") not in R: continue
    a, b = stg(p, "ours"), stg(p, "highs")
    if a is None or b is None: continue
    ra, rb = R[(p, "ours")], R[(p, "highs")]
    rows.append(dict(p=p, nnz=pr["nnz"], a=a, b=b, oka=ok(ra["result"]["status"]), okb=ok(rb["result"]["status"]),
                     rssa=ra["max_rss_mb"], rssb=rb["max_rss_mb"], old=pr["ratio"]))
f1 = lambda x: "—" if x is None else (f"{x:.0f}" if x >= 100 else f"{x:.1f}")
def sz(s): return "—" if not s["size"] else f"{s['size']['rows']}×{s['size']['cols']} / {s['size']['nnz']}"
print("## 表 1: 全体と段階の秒 (当方 / HiGHS)\n")
print("| 問題 | 元の nnz | 全体 | 比 (前の比) | 前処理 | 根の LP | 根の残り | 木 | ノード | 秒/ノード | 最大 RSS MB |")
print("|---|---:|---|---|---|---|---|---|---|---|---|")
for r in rows:
    a, b = r["a"], r["b"]
    ta = f"{f1(a['T'])}{'' if r['oka'] else '*'}"; tb = f"{f1(b['T'])}{'' if r['okb'] else '*'}"
    spn = lambda s, n: "—" if not n or n <= 1 or s["TREE"] <= 0 else f"{s['TREE'] / n * 1000:.0f}ms"
    ratio = (a["T"] + 1) / (b["T"] + 1)
    print(f"| {r['p']} | {r['nnz']} | {ta} / {tb} | {ratio:.2f} ({'—' if r['old'] is None else r['old']}) | {f1(a['PRE'])} / {f1(b['PRE'])} | {f1(a['LP'])} / {f1(b['LP'])} | "
          f"{f1(a['ROOT'])} / {f1(b['ROOT'])} | {f1(a['TREE'])} / {f1(b['TREE'])} | {a['nodes']} / {b['nodes']} | {spn(a, a['nodes'])} / {spn(b, b['nodes'])} | {r['rssa']} / {r['rssb']} |")
print("\n(* は時間切れ。比は (当方+1)/(HiGHS+1)、前の比は vshighs_20261117 の問題単位の比。)\n")
print("## 表 2: 前処理の後の大きさと根の LP\n")
print("| 問題 | 前処理の後 行×列 / nnz (当方) | (HiGHS) | 根の LP 反復 (当方 / HiGHS) | 根の LP の ms/反復 (当方 / HiGHS) | 当方の根のカットのラウンド | 当方の再スタート / HiGHS |")
print("|---|---|---|---|---|---:|---|")
for r in rows:
    a, b = r["a"], r["b"]
    ia, ib = a.get("rootlp_iters"), b.get("rootlp_iters")
    pa = f"{a['LP'] / ia * 1000:.2f}" if ia else "—"; pb = f"{b['LP'] / ib * 1000:.2f}" if ib else "—"
    print(f"| {r['p']} | {sz(a)} | {sz(b)} | {ia if ia else ('未完' if not a.get('rootlp_done', True) else '—')} / {ib if ib else '未完'} | {pa} / {pb} | {a['rounds']} | {a['restarts']} / {b['restarts']} |")
json.dump([dict(p=r["p"], nnz=r["nnz"], oka=r["oka"], okb=r["okb"], rssa=r["rssa"], rssb=r["rssb"],
                a={k: r["a"][k] for k in ("T", "PRE", "LP", "ROOT", "TREE", "nodes", "rootlp_iters", "size", "rounds", "restarts")},
                b={k: r["b"][k] for k in ("T", "PRE", "LP", "ROOT", "TREE", "nodes", "rootlp_iters", "size", "restarts")}) for r in rows],
          open(D / "stages.json", "w"), ensure_ascii=False, indent=0, default=float)
