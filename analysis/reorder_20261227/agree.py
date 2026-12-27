"""reorder_mps.py の確かめ: ×1・q1・q2 から作った順がどれだけ一致するか (md5 と列の位置の一致)、行の近さ (同じ行の列の番号の散らばり)。
python3 agree.py > agree.txt"""
import hashlib, json, sys
from pathlib import Path
C = Path("/home/user/enomoto_solver/.miplib_cache"); D = Path(__file__).resolve().parent
ps = sorted({j[0].split("__")[0] for j in json.load(open(D.parent / "frac_20261226/jobs_oq_t1.json"))})
def read(f):
    rows, cols, obj, sec, ent = [], [], None, None, {}
    for line in open(f):
        if line[:1] not in (" ", "\t") and line.strip(): sec = line.split()[0]; continue
        t = line.split()
        if not t: continue
        if sec == "ROWS":
            if t[0] == "N" and obj is None: obj = t[1]
            else: rows.append(t[1])
        elif sec == "COLUMNS" and "'MARKER'" not in line:
            if not cols or cols[-1] != t[0]: cols.append(t[0])
            for i in range(1, len(t) - 1, 2):
                if t[i] != obj: ent.setdefault(t[i], []).append(len(cols) - 1)
    return rows, cols, ent
SIG = {}
def sig(f):
    # 列の中身の署名 (目的の係数と、係数の多重集合)。署名の並びが一致すれば、違いは見分けのつかない列の入れ替えだけ
    sec = None; obj = None; d = {}; order = []
    for line in open(f):
        if line[:1] not in (" ", "\t") and line.strip(): sec = line.split()[0]; continue
        t = line.split()
        if not t: continue
        if sec == "ROWS" and t[0] == "N" and obj is None: obj = t[1]
        elif sec == "COLUMNS" and "'MARKER'" not in line:
            if t[0] not in d: d[t[0]] = [0.0, []]; order.append(t[0])
            for i in range(1, len(t) - 1, 2):
                if t[i] == obj: d[t[0]][0] = float(t[i + 1])
                else: d[t[0]][1].append(float(t[i + 1]))
    return [(d[c][0], tuple(sorted(d[c][1]))) for c in order]
def span(f):
    rows, cols, ent = read(f); n = max(len(cols), 1)
    s = [(max(v) - min(v)) / n for v in ent.values() if len(v) > 1]
    return sum(s) / max(len(s), 1), cols, rows
md5 = lambda f: hashlib.md5(open(f, "rb").read()).hexdigest()
tot = {"same3": 0}; agg = []
print("問題 | 3 つの md5 が同じ | 列の位置の一致 q1r・q2r 対 r | 署名の並びの一致 q1r・q2r 対 r | 行の幅の平均 ×1 / q1 / r")
for p in ps:
    fr = [C / f"{p}{v}.mps" for v in ("__r", "__q1r", "__q2r")]
    same = len({md5(f) for f in fr}) == 1; tot["same3"] += same
    s1, c1, _ = span(C / f"{p}.mps"); sq, _, _ = span(C / f"{p}__q1.mps"); sr, cr, _ = span(fr[0])
    pos = {c: k for k, c in enumerate(cr)}; a = []; sr0 = sig(fr[0]); b = []
    for f in fr[1:]:
        _, cq, _ = span(f); a.append(sum(pos[c] == k for k, c in enumerate(cq)) / len(cq))
        sq1 = sig(f); b.append(sum(x == y for x, y in zip(sr0, sq1)) / len(sr0))
    agg.append((s1, sq, sr, min(b)))
    print(f"{p} | {'同じ' if same else '違う'} | {a[0]:.3f} {a[1]:.3f} | {b[0]:.3f} {b[1]:.3f} | {s1:.3f} / {sq:.3f} / {sr:.3f}", flush=True)
n = len(ps); m = lambda k: sum(x[k] for x in agg) / n
print(f"まとめ: 3 つが同じファイル {tot['same3']}/{n}; 署名の並びが 3 つとも一致 {sum(x[3] == 1 for x in agg)}/{n} (0.99 以上 {sum(x[3] >= 0.99 for x in agg)}); 行の幅の平均 (問題の平均) ×1 {m(0):.3f} q1 {m(1):.3f} r {m(2):.3f}")
