"""LCGNODE 段 2: ノードの特徴が当たり (刈った・解) と外れ (予算切れ・汚れた) を分けるか: python feat.py [rec.jsonl]
問題ごとに (問題の間の違いが混ざらないように)、特徴ごとの AUC (当たりの回の値が外れの回の値より大きい確率、同点は半分。0.5 なら分けない、
1 か 0 に近いほど分ける) と、当たり・外れの中央値を出す。回の数が当たり・外れとも 5 未満の問題は AUC を出さない。"""
import collections, json, sys
from pathlib import Path
D = Path(__file__).resolve().parent
rows = [json.loads(l) for l in open(sys.argv[1] if len(sys.argv) > 1 else D / "rec.jsonl")]
F = ["depth", "plunge", "free_int", "p0", "gap", "d", "c", "q", "a_lcg", "a_tree", "assum", "anc_secs"]


def auc(pos, neg):
    if not pos or not neg:
        return None
    s = 0.0
    for a in pos:
        for b in neg:
            s += 1.0 if a > b else 0.5 if a == b else 0.0
    return s / (len(pos) * len(neg))


def med(v):
    v = sorted(v)
    return v[len(v) // 2] if v else None


by = collections.defaultdict(list)
for r in rows:
    by[(r["problem"], r["cfg"])].append(r)
for (p, c), rs in sorted(by.items()):
    hit = [r for r in rs if r.get("hit")]
    miss = [r for r in rs if not r.get("hit")]
    secs_h = sum(r.get("secs", 0) for r in hit)
    secs_m = sum(r.get("secs", 0) for r in miss)
    kinds = collections.Counter(r["result"].split(" (")[0] for r in rs)
    print(f"== {p} {c}: 回 {len(rs)} (当たり {len(hit)} {secs_h:.1f}s、外れ {len(miss)} {secs_m:.1f}s) 結果 {dict(kinds)}")
    if len(hit) < 5 or len(miss) < 5:
        continue
    out = []
    for f in F:
        ph = [r[f] for r in hit if r.get(f) is not None]
        pm = [r[f] for r in miss if r.get(f) is not None]
        a = auc(ph, pm)
        if a is not None:
            out.append((abs(a - 0.5), f, a, med(ph), med(pm)))
    for _, f, a, mh, mm in sorted(out, reverse=True):
        print(f"   {f:9s} AUC {a:.3f}  中央値 当たり {mh} / 外れ {mm}")
