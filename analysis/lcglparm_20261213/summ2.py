"""LCGLPARM の 2 回目の集計 (def・lpa (=1)・lpg (=g) の 3 つ): python analysis/lcglparm_20261213/summ2.py res2_s*.jsonl > summ2.md
- 1 節: (集合, スレッド数) ごとに、解けた数と秒の比 (腕 / def、ずらし 10 秒の幾何平均。解けなかった回は上限の秒)。
- 2 節: 問題ごとの秒と、途中の LP の数え (HEAD5 の問い):
  - LP を解いた回数・そのうち証明の行で切れた割合・間引いた数 (`g`)
  - 深さ (決定の数) の分布: 解いた回と切れた回の深さの中央 (区分 [2^k, 2^(k+1)) の下端で数える)
  - LP 1 回の平均の手間 ÷ 探索の 1 ノードの平均の手間 (LP を除く LCG の手間 ÷ ノードの数)
  - 葉の LP の数 ÷ ノードの数 を腕ごと (nolp・lp) に (途中の LP で葉の LP が減ったかを見る。連続列のない問題は葉の LP を解かないので 0)
  - 途中の LP の証明から学んだ節: 木の溜めに入った数・矛盾に使われた数・締めに使われた数 (LCG の節全体の数と並べる)"""
import json, math, sys
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent
files = [Path(x) for x in sys.argv[1:]] or sorted(D.glob("res2_s*.jsonl"))
rows = [json.loads(l) for f in files for l in f.read_text().splitlines() if l.strip()]
by = defaultdict(dict)
for r in rows:
    arm, th = r["cfg"].split("_")
    by[(r["set"], th, r["problem"], r["seed"])][arm] = r


def solved(r):
    return r["result"].get("status") in ("optimal", "infeasible")


def secs(r):
    return float(r["result"].get("time") or r["tl"]) if solved(r) else float(r["tl"])


def st_s(r):
    return f"{secs(r):.1f}" if solved(r) else f"({r['result'].get('status')} {secs(r):.0f})"


def agg(r):
    """LCGLPARM: の行の和 (再スタートで行が複数出る)"""
    a = {"nolp": defaultdict(float), "lp": defaultdict(float)}
    nl = defaultdict(float)
    dep = [0] * 16
    cut = [0] * 16
    for x in r["result"].get("lparm") or []:
        for k in a:
            for kk, v in x[k].items():
                a[k][kk] += v
        for kk, v in x["node_lp"].items():
            if isinstance(v, (int, float)):
                nl[kk] += v
        for i, v in enumerate(x["node_lp"].get("by_depth", [])):
            dep[i] += v
        for i, v in enumerate(x["node_lp"].get("cut_by_depth", [])):
            cut[i] += v
    t = defaultdict(int)
    for x in r["result"].get("lptree") or []:
        for kk, v in x.items():
            if kk != "tid":
                t[kk] += v
    return a, nl, dep, cut, t


def med(h):
    n = sum(h)
    if n == 0:
        return "-"
    c = 0
    for i, v in enumerate(h):
        c += v
        if 2 * c >= n:
            return str(1 << i)
    return "-"


print("# LCGLPARM の 2 回目 (def・lpa (=1)・lpg (=g、LP の腕の中で LP を解くノードを引き比べで間引く))\n")
print("## 1. 集合ごと\n")
print("| 集合 | スレッド | 組 | 解けた def / lpa / lpg | 秒の比 lpa / def | 秒の比 lpg / def | lpg / lpa |")
print("|---|---|---|---|---|---|---|")
grp = defaultdict(list)
for (st, th, p, sd), v in by.items():
    if all(k in v for k in ("def", "lpa", "lpg")):
        grp[(st, th)].append((p, sd, v))


def gm(xs, a, b):
    lr = [math.log((secs(v[a]) + 10) / (secs(v[b]) + 10)) for _, _, v in xs]
    return math.exp(sum(lr) / len(lr))


for (st, th), xs in sorted(grp.items()):
    ns = [sum(solved(v[k]) for _, _, v in xs) for k in ("def", "lpa", "lpg")]
    print(f"| {st} | {th} | {len(xs)} | {ns[0]} / {ns[1]} / {ns[2]} | {gm(xs, 'lpa', 'def'):.3f} | {gm(xs, 'lpg', 'def'):.3f} | {gm(xs, 'lpg', 'lpa'):.3f} |")

print("\n## 2. 問題ごとの途中の LP (lpa・lpg の回)\n")
print("| 集合 | スレッド | 問題 | 種 | def 秒 | 腕 | 秒 | 区切り nolp / lp | LP 回数 | 切れた割合 | 間引いた | 深さの中央 解いた / 切れた | LP 1 回 ÷ 探索 1 ノード (手間) | 葉の LP ÷ ノード nolp / lp | LP の節 木に入った / 矛盾 / 締め | LCG の節 入った / 矛盾 / 締め |")
print("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
for (st, th), xs in sorted(grp.items()):
    for p, sd, v in sorted(xs, key=lambda x: (x[0], x[1])):
        for arm in ("lpa", "lpg"):
            a, nl, dep, cut, t = agg(v[arm])
            calls = nl["calls"]
            nodes = a["nolp"]["nodes"] + a["lp"]["nodes"]
            lcg_tk = a["nolp"]["ticks"] + a["lp"]["ticks"]
            per_node = (lcg_tk - nl["ticks"]) / nodes if nodes else float("nan")
            per_lp = nl["ticks"] / calls if calls else float("nan")
            ratio = f"{per_lp / per_node:.3g}" if calls and nodes and per_node > 0 else "-"
            lf = lambda k: f"{a[k]['leaves'] / a[k]['nodes']:.3g}" if a[k]["nodes"] else "-"  # noqa: E731
            cr = f"{nl['proofs'] / calls:.2f}" if calls else "-"
            print(f"| {st} | {th} | {p} | {sd} | {st_s(v['def'])} | {arm} | {st_s(v[arm])} | {int(a['nolp']['n'])} / {int(a['lp']['n'])} | {int(calls)} | {cr} | {int(nl['skipped'])} | "
                  f"{med(dep)} / {med(cut)} | {ratio} | {lf('nolp')} / {lf('lp')} | {t['lp_added']} / {t['lp_conflict']} / {t['lp_tighten']} | {t['lcg_added']} / {t['lcg_conflict']} / {t['lcg_tighten']} |")
