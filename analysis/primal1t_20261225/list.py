"""1T で解なし・HiGHS より 5% 以上悪い問題の一覧 (既存の行だけ、600 秒・種 1): python3 list.py
当方 = rel240f と sidebyside、HiGHS = rel240*・sidebyside の highs_t1 (行が複数なら中央値)。差 = |z − z*の近い方| でなく、
(当方 − HiGHS)/max(|当方|,|HiGHS|) (最小化にそろえた符号、正が当方が悪い)。"""
import collections, glob, json, statistics as st
from pathlib import Path
R = Path(__file__).resolve().parents[2] / "analysis"
D = collections.defaultdict(lambda: collections.defaultdict(list)); sense = {}
for f in sorted(R.glob("rel240*/res*.jsonl")) + sorted(R.glob("sidebyside_20261224/res*.jsonl")):
    if "try" in f.name or "dup" in f.name: continue
    s = f.parent.name.split("_")[0]
    for r in map(json.loads, open(f)):
        c = r.get("cfg", ""); q = r["result"]
        if r.get("tl", 600) != 600 or r.get("seed", 1) != 1: continue
        z, b = q.get("objective"), q.get("bound")
        if z is not None and b is not None and abs(z) < 1e19 and abs(b) < 1e19 and abs(z - b) > 1e-6 * max(1, abs(z)): sense.setdefault(r["problem"], collections.Counter())[1 if z > b else -1] += 1
        if z is not None and abs(z) >= 1e19: z = None
        if c.startswith("highs") or (c.startswith("def") and s in ("rel240f", "sidebyside")): D[r["problem"]][c].append((s, z, q.get("status", ""), q.get("time")))
EX = {"trento1", "supportcase42", "neos-873061"}
rows = []
for p, v in sorted(D.items()):
    sg = max(sense.get(p, {1: 1}).items(), key=lambda t: t[1])[0]
    med = lambda c: (lambda L: st.median(L) if L else None)([sg * z for _, z, _, _ in v.get(c, []) if z is not None])
    H1, H4 = med("highs_t1"), med("highs_t4")
    gap = lambda a, h: None if a is None or h is None else (a - h) / max(abs(a), abs(h), 1e-9)
    o1 = [(s, None if z is None else sg * z) for s, z, _, _ in v.get("def_t1", [])]; o4 = [(s, None if z is None else sg * z) for s, z, _, _ in v.get("def_t4", [])]
    if H1 is None: continue
    n_none = sum(z is None for _, z in o1); infeas = any("nfeas" in str(q) for *_, q, _ in v.get("def_t1", []) + v.get("highs_t1", []))
    if infeas: continue
    g1 = [gap(z, H1) for _, z in o1 if z is not None]; g4 = [gap(z, H1) for _, z in o4 if z is not None]
    if n_none or (g1 and max(g1) >= .05):
        t = "a" if n_none == len(o1) else ("a?" if n_none else "b")
        ok4 = [z is not None and gap(z, H1) < .05 for _, z in o4]
        rows.append((t, p, o1, o4, sg, H1, H4, g1, g4, ok4, len(v["highs_t1"]), sum(z is None for _, z, _, _ in v["highs_t1"])))
if __name__ == "__main__":
    f = lambda z, sg: "なし" if z is None else f"{z * sg:.6g}"
    print("| 型 | 問題 | 当方 1T | 当方 4T | HiGHS 1T (中央値、行の数/解なし) | HiGHS 4T | 差 1T | 差 4T | 4T では |\n|---|---|---|---|---|---|---|---|---|")
    for t, p, o1, o4, sg, H1, H4, g1, g4, ok4, n, nn in sorted(rows, key=lambda r: (r[0], -max(r[7], default=9))):
        print(f"| {t} | {p}{' (除く)' if p in EX else ''} | {' / '.join(f(z, sg) for _, z in o1)} | {' / '.join(f(z, sg) for _, z in o4)} | {f(H1, sg)} ({n}/{nn}) | {f(H4, sg)} | {'・'.join(f'{x:.2f}' for x in g1) or '-'} | {'・'.join(f'{x:.2f}' for x in g4) or '-'} | {'良い' if all(ok4) else '悪い' if not any(ok4) else '割れる'} |")
    c = collections.Counter((r[0], "良い" if all(r[9]) else "悪い" if not any(r[9]) else "割れる") for r in rows if r[1] not in EX); print("\n", len(rows), dict(c))
