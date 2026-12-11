"""p58.py の結果の集計: python p58sum.py res_*.jsonl 腕A 腕B  (A/B の (時間+1) の幾何平均、解けた数、研磨・元の問題での確かめの回数と秒)"""
import json, math, re, sys
rows = [json.loads(l) for l in open(sys.argv[1])]
A, B = sys.argv[2], sys.argv[3]
TL = max(r["tl"] for r in rows)
by = {}
for r in rows:
    by.setdefault((r["problem"], r["seed"]), {})[r["cfg"]] = r
t = lambda r: r["time"] if r["status"] == "optimal" and r["time"] is not None else TL
lr = []; solved = {A: 0, B: 0}; diffs = []
agg = {A: [0, 0.0, 0, 0, 0.0], B: [0, 0.0, 0, 0, 0.0]}  # need polishes, polish secs, origchk checked, polished-there, origchk secs
for k, d in by.items():
    if A in d and B in d:
        lr.append(math.log((t(d[A]) + 1) / (t(d[B]) + 1)))
        for c in (A, B):
            solved[c] += d[c]["status"] == "optimal"
            for s in d[c].get("stats", []):
                m = re.search(r"incumbent polishes (\d+) \(replaced \d+\), ([0-9.]+)s; polished on acceptance \(POLISH_NEED\) (\d+)", s)
                if m: agg[c][0] += int(m.group(3)); agg[c][1] += float(m.group(2))
                m = re.search(r"checked (\d+) incumbents.*?(\d+) polished there.*? not mappable, ([0-9.]+)s", s)
                if m: agg[c][2] += int(m.group(1)); agg[c][3] += int(m.group(2)); agg[c][4] += float(m.group(3))
        a, b = d[A], d[B]
        if a["status"] != b["status"] or abs(t(a) - t(b)) > max(2, 0.25 * t(b)):
            diffs.append((k, a["status"], round(t(a), 1), b["status"], round(t(b), 1)))
print(f"pairs {len(lr)} geo {A}/{B} {math.exp(sum(lr)/len(lr)):.3f} solved {A} {solved[A]} {B} {solved[B]}")
for c in (A, B):
    print(f"{c}: polished on acceptance {agg[c][0]} (incumbent polish secs {agg[c][1]:.2f}), origchk checked {agg[c][2]}, polished in original {agg[c][3]}, origchk secs {agg[c][4]:.3f}")
for x in sorted(diffs): print(x)
