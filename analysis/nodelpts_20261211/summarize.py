"""NODELPTS の計測 (res_s*.jsonl) をまとめる: python analysis/nodelpts_20261211/summarize.py [tag]
(tag を付けると res<tag>_s*.jsonl をまとめる。例: 12 で NODELPTS=12 の計測。2 つ目の引数で def と比べる腕 (既定 nlt、fix も可))
- 対は (問題, スレッド数, 上限, 種)。腕 def と nlt を比べる。
- 解けた = optimal か infeasible (memory_limit は解けなかった扱い)。時間は上限で頭打ち (解けなければ上限)。
- 時間比は shifted geometric mean (shift 1 秒) の nlt / def。どちらかが解けた対だけで取る。
- primal-dual gap = |obj - bound| / max(|obj|, |bound|) (解なしは 1)。両方とも解けなかった対の算術平均。
- 腕の選ばれた回数は NODELPTS の途中の行 (64・128・… ノードごと) の各 tid の増分を足す (回数が減ったら再始動などの新しい列とみる。
  nlt_lines は最後の 120 行だけなので、長い解き方では始めの方が欠ける)
  (終わりの行 "end" は使わない。edcb2efff の版では、木のノードを選ばなかった物 (根で解けた、根の並列・再始動の補助の物) も全部 0 の行を出していた)。"""
import json, math, re, sys
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent
rows = []
TAG = sys.argv[1] if len(sys.argv) > 1 else ""
A = sys.argv[2] if len(sys.argv) > 2 else "nlt"  # def と比べる腕 (nlt か fix)
for f in sorted(D.glob(f"res{TAG}_s*.jsonl")):
    for l in f.read_text().splitlines():
        if l.strip(): rows.append(json.loads(l))
by = defaultdict(dict)
for r in rows:
    by[(r["problem"], r["threads"], r["tl"], r["seed"], r["set"])][r["arm"]] = r
SOLVED = ("optimal", "infeasible")


def t_of(r):
    x = r["result"]
    return min(x.get("time") or r["tl"], r["tl"]) if x.get("status") in SOLVED else r["tl"]


def gap(r):
    x = r["result"]; o, b = x.get("objective"), x.get("bound")
    if o is None or b is None or not math.isfinite(o) or not math.isfinite(b): return 1.0
    d = max(abs(o), abs(b))
    return 0.0 if d == 0 else min(abs(o - b) / d, 1.0)


LINE = re.compile(r"NODELPTS tid (\d+) nodes (\d+): nolp (\d+) .*?, lp (\d+) .*?, default (\d+) .*?, strong (\d+) ")


def picks(r):
    return [sum(b[k] for b in trend(r)) for k in range(4)]


BUCKETS = [(0, 512), (512, 8192), (8192, 1 << 62)]


def trend(r):
    """ノード数の区間 (BUCKETS) ごとの、腕の選ばれた回数の増分 (各 tid の途中の行の差)。"""
    seq = defaultdict(list)
    for s in r["result"].get("nlt_lines", []):
        m = LINE.search(s)
        if m: seq[int(m.group(1))].append((int(m.group(2)), [int(m.group(k)) for k in range(3, 7)]))
    acc = [[0] * 4 for _ in BUCKETS]
    for v in seq.values():
        prev = [0] * 4
        for nodes, c in v:
            if any(c[k] < prev[k] for k in range(4)): prev = [0] * 4  # 再始動などで数え直した (新しい列)
            b = next(i for i, (lo, hi) in enumerate(BUCKETS) if lo <= nodes < hi)
            for k in range(4): acc[b][k] += c[k] - prev[k]
            prev = c
    return acc


def sgm(v, s=1.0):
    return math.exp(sum(math.log(x + s) for x in v) / len(v)) - s


out = []
miss = [k for k, v in by.items() if not {"def", A} <= set(v)]
out.append(f"結果 {len(rows)} 行、対 {len(by)} (欠け {len(miss)})")
bad = []
for k, v in by.items():
    zs = [(a, r["result"]["objective"]) for a, r in v.items() if r["result"].get("status") == "optimal"]
    if any(abs(z - zs[0][1]) > 1e-6 * max(1, abs(zs[0][1])) for _, z in zs): bad.append((k, zs))
    for a, r in v.items():
        if r["result"].get("status") not in SOLVED + ("time_limit", "memory_limit"): bad.append((k, a, r["result"].get("status")))
out.append(f"目的値の食い違い・異常な状態: {bad if bad else 'なし'}")
for grp in [("cpsat", 1), ("cpsat", 4), ("p58", 1), ("p58", 4)]:  # def と腕 A を比べる
    ks = [k for k in by if k[4] == grp[0] and k[1] == grp[1] and {"def", A} <= set(by[k])]
    if not ks: continue
    sd = sum(by[k]["def"]["result"]["status"] in SOLVED for k in ks)
    sn = sum(by[k][A]["result"]["status"] in SOLVED for k in ks)
    one = [k for k in ks if by[k]["def"]["result"]["status"] in SOLVED or by[k][A]["result"]["status"] in SOLVED]
    ratio = sgm([t_of(by[k][A]) for k in one]) / sgm([t_of(by[k]["def"]) for k in one]) if one else float("nan")
    both = [k for k in ks if k not in one]
    gd = sum(gap(by[k]["def"]) for k in both) / len(both) if both else float("nan")
    gn = sum(gap(by[k][A]) for k in both) / len(both) if both else float("nan")
    pk = [sum(picks(by[k][A])[i] for k in ks) for i in range(4)]
    tot = sum(pk) or 1
    out.append(f"\n## {grp[0]} {grp[1]}T (対 {len(ks)})")
    out.append(f"解けた数 def {sd} / {A} {sn}; 時間比 {A}/def (sgm shift 1、片方でも解けた {len(one)} 対) {ratio:.3f}; "
               f"両方解けない {len(both)} 対の gap 平均 def {gd:.4f} / {A} {gn:.4f}")
    out.append("腕の選ばれた割合 nolp/lp/default/strong: " + " / ".join(f"{100 * x / tot:.1f}%" for x in pk) + f" (計 {sum(pk)})")
    tr = [[sum(trend(by[k][A])[b][i] for k in ks) for i in range(4)] for b in range(len(BUCKETS))]
    for (lo, hi), c in zip(BUCKETS, tr):
        t = sum(c) or 1
        out.append(f"  推移 (tid ごとのノード数 {lo}〜{hi if hi < 1 << 60 else '∞'} の区間): " + " / ".join(f"{100 * x / t:.1f}%" for x in c) + f" (計 {sum(c)})")
    out.append(f"| 問題 | 種 | def 状態 | def 時間 | {A} 状態 | {A} 時間 | def gap | {A} gap | {A} の腕 (nolp/lp/def/strong) |")
    out.append("|---|---|---|---|---|---|---|---|---|")
    for k in sorted(ks):
        d, n = by[k]["def"], by[k][A]
        out.append(f"| {k[0]} | {k[3]} | {d['result']['status']} | {t_of(d):.1f} | {n['result']['status']} | {t_of(n):.1f} | "
                   f"{gap(d):.4f} | {gap(n):.4f} | {'/'.join(map(str, picks(n)))} |")
print("\n".join(out))
